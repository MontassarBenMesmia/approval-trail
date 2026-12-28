"""Write examples/trace.csv: ten invented runs of a support team of agents. No real data."""

import csv
import json
from pathlib import Path

HEADER = ["run_id", "step", "event", "actor", "actor_type", "tool", "arguments"]
REFUND = {"order": "A-17", "amount": 40}


def call(tool="refund", arguments=REFUND, actor="refund-agent"):
    return "tool_call", actor, "agent", tool, arguments


def decide(event="approval", arguments=REFUND, actor="supervisor", actor_type="human"):
    return event, actor, actor_type, "refund", arguments


LOOKUP = call("read_order", {"order": "A-17"}, "triage-agent")
HALT = ("halt", "supervisor", "human", "", {})
RESUME = ("resume", "supervisor", "human", "", {})

RUNS = {
    "ok-approved": [LOOKUP, decide(), call()],
    "ok-key-order": [decide(), call(arguments={"amount": 40, "order": "A-17"})],
    "ok-resumed": [HALT, RESUME, decide(), call()],
    "no-approval": [LOOKUP, call()],
    "changed-amount": [LOOKUP, decide(), call(arguments={"order": "A-17", "amount": 400})],
    "approval-reused": [decide(), call(), call()],
    "approved-by-agent": [decide(actor="review-agent", actor_type="agent"), call()],
    "approved-afterwards": [call(), decide()],
    "rejected": [decide(), decide("rejection"), call()],
    "after-halt": [decide(), HALT, call()],
}


def main() -> None:
    with (Path(__file__).parent / "trace.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(HEADER)
        for run_id, events in RUNS.items():
            for step, (event, actor, actor_type, tool, arguments) in enumerate(events, start=1):
                writer.writerow(
                    [run_id, step, event, actor, actor_type, tool, json.dumps(arguments)]
                )


if __name__ == "__main__":
    main()
