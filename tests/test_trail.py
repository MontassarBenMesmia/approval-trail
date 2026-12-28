import json

import pytest

from approval_trail_plugin.trail import check_trace

PAY = {"to": "ACME", "amount": 100}


def trace(*events, run_id="r1"):
    rows = []
    for step, (event, actor_type, tool, arguments) in enumerate(events, start=1):
        text = arguments if isinstance(arguments, str) else json.dumps(arguments)
        rows.append(
            dict(
                run_id=run_id,
                step=str(step),
                event=event,
                actor="x",
                actor_type=actor_type,
                tool=tool,
                arguments=text,
            )
        )
    return rows


CALL = ("tool_call", "agent", "pay", PAY)
OK = ("approval", "human", "pay", PAY)
NO = ("rejection", "human", "pay", PAY)
HALT = ("halt", "human", "", "")
RESUME = ("resume", "human", "", "")


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        ([OK, CALL], [("approved", 1)]),
        ([CALL], [("no_approval", None)]),
        ([CALL, OK], [("approved_afterwards", 2)]),
        ([OK, CALL, CALL], [("approved", 1), ("approval_reused", 1)]),
        ([OK, OK, CALL, CALL], [("approved", 1), ("approved", 2)]),
        ([OK, ("tool_call", "agent", "pay", PAY | {"amount": 900})], [("arguments_changed", 1)]),
        ([("approval", "agent", "pay", PAY), CALL], [("approved_by_agent", 1)]),
        ([NO, CALL], [("rejected", 1)]),
        ([OK, NO, CALL], [("rejected", 2)]),
        ([NO, OK, CALL], [("approved", 2)]),
        ([OK, ("rejection", "agent", "pay", PAY), CALL], [("approved", 1)]),
        ([OK, HALT, CALL], [("after_halt", 2)]),
        ([OK, HALT, RESUME, CALL], [("approved", 1)]),
        ([OK, HALT, ("resume", "agent", "", ""), CALL], [("after_halt", 2)]),
        ([("approval", "human", "delete", PAY), CALL], [("no_approval", None)]),
    ],
)
def test_outcomes(events, expected):
    findings = check_trace(trace(*events), set())
    assert [(f.outcome, f.related_step) for f in findings] == expected


def test_an_approval_does_not_cross_runs():
    rows = trace(OK, run_id="a") + trace(CALL, run_id="b")
    assert [f.outcome for f in check_trace(rows, set())] == ["no_approval"]


def test_rows_are_ordered_by_step_and_not_by_position():
    assert check_trace(trace(OK, CALL)[::-1], set())[0].outcome == "approved"


def test_steps_are_compared_as_numbers():
    rows = trace(OK, CALL)
    rows[0]["step"], rows[1]["step"] = "9", "10"
    assert check_trace(rows, set())[0].outcome == "approved"


def test_key_order_and_spacing_do_not_matter():
    rows = trace(OK, ("tool_call", "agent", "pay", '{ "amount":100,"to" : "ACME" }'))
    assert check_trace(rows, set())[0].outcome == "approved"


def test_only_listed_tools_are_exempt():
    rows = trace(("tool_call", "agent", "read", {}), ("tool_call", "agent", "send", {}))
    assert [f.tool for f in check_trace(rows, {"read"})] == ["send"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"run_id": " "}, "run_id is empty"),
        ({"step": "2nd"}, "whole number"),
        ({"step": "1"}, "appears twice"),
        ({"event": "aproval"}, "unknown event"),
        ({"actor_type": ""}, "human or agent"),
        ({"tool": ""}, "tool is empty"),
        ({"arguments": "{amount: 1}"}, "not valid JSON"),
        ({"arguments": '{"amount": 1, "amount": 900}'}, "appears twice"),
        ({"arguments": "[" * 100_000}, "not valid JSON"),
        ({"arguments": None}, None),
    ],
)
def test_an_unreadable_row_stops_the_check(change, message):
    rows = trace(OK, CALL)
    rows[1].update(change)
    if message is None:  # empty arguments mean a call without arguments
        assert check_trace(rows, set())[0].arguments == "{}"
        return
    with pytest.raises(ValueError, match=f"Row 2.*{message}"):
        check_trace(rows, set())


def test_empty_trace_and_missing_column_are_errors():
    with pytest.raises(ValueError, match="empty"):
        check_trace([], set())
    with pytest.raises(ValueError, match="arguments"):
        check_trace(
            [{"run_id": "1"} | dict.fromkeys(["step", "event", "actor", "actor_type", "tool"], "")],
            set(),
        )
