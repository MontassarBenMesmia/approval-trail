"""Match every action in a recorded agent run to the human decision that allowed it."""

import json
from collections import defaultdict
from dataclasses import asdict, dataclass

COLUMNS = ("run_id", "step", "event", "actor", "actor_type", "tool", "arguments")
EVENTS = ("tool_call", "approval", "rejection", "halt", "resume")
ACTOR_TYPES = ("human", "agent")

APPROVED = "approved"
AFTER_HALT = "after_halt"
REJECTED = "rejected"
REUSED = "approval_reused"
NOT_HUMAN = "approved_by_agent"
CHANGED = "arguments_changed"
LATE = "approved_afterwards"
MISSING = "no_approval"
REASONS = (AFTER_HALT, REJECTED, REUSED, NOT_HUMAN, CHANGED, LATE, MISSING)


@dataclass(frozen=True)
class Event:
    run_id: str
    step: int
    event: str
    actor: str
    actor_type: str
    tool: str
    arguments: str

    @property
    def action(self) -> tuple[str, str]:
        return self.tool, self.arguments


@dataclass(frozen=True)
class Finding:
    run_id: str
    step: int
    actor: str
    tool: str
    arguments: str
    outcome: str
    related_step: int | None  # the decision or halt that explains the outcome

    def to_dict(self) -> dict:
        return asdict(self)


def _no_duplicate_keys(pairs: list[tuple]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("the same key appears twice")
    return result


def _canonical(raw: str) -> str:
    """Same arguments, same text: key order and spacing must not matter."""
    value = json.loads(raw or "{}", object_pairs_hook=_no_duplicate_keys)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def parse_events(rows: list[dict]) -> list[Event]:
    """Read trace rows. A row that cannot be read stops the check: skipping it could hide an action."""
    if not rows:
        raise ValueError("The trace is empty")
    if missing := [column for column in COLUMNS if column not in rows[0]]:
        raise ValueError(f"The trace has no column: {', '.join(missing)}")

    events, seen = [], set()
    for number, row in enumerate(rows, start=1):
        values = {column: (row[column] or "").strip() for column in COLUMNS}
        if not values["run_id"]:
            raise ValueError(f"Row {number}: run_id is empty")
        if values["event"] not in EVENTS:
            raise ValueError(f"Row {number}: unknown event {values['event']!r}")
        if values["actor_type"] not in ACTOR_TYPES:
            raise ValueError(f"Row {number}: actor_type must be human or agent")
        if values["event"] not in ("halt", "resume") and not values["tool"]:
            raise ValueError(f"Row {number}: tool is empty")
        try:
            values["step"] = int(values["step"])
        except ValueError:
            raise ValueError(f"Row {number}: step is not a whole number") from None
        try:
            values["arguments"] = _canonical(values["arguments"])
        except (ValueError, RecursionError) as error:
            raise ValueError(f"Row {number}: arguments are not valid JSON ({error})") from None

        position = values["run_id"], values["step"]
        if position in seen:
            raise ValueError(f"Row {number}: step {position[1]} appears twice in run {position[0]}")
        seen.add(position)
        events.append(Event(**values))
    return events


def check_run(events: list[Event], read_only_tools: set[str]) -> list[Finding]:
    """Classify each action of one run. One human approval allows one identical action."""
    events = sorted(events, key=lambda event: event.step)
    open_approvals: dict[tuple, list[int]] = defaultdict(list)
    used, rejected, by_agent = {}, {}, {}
    halted_at = None
    findings = []

    for event in events:
        if event.event == "halt":
            halted_at = event.step
        elif event.event == "resume":
            if event.actor_type == "human":
                halted_at = None
        elif event.event == "approval":
            if event.actor_type == "human":
                open_approvals[event.action].append(event.step)
                rejected.pop(event.action, None)
            else:
                by_agent[event.action] = event.step
        elif event.event == "rejection":
            if event.actor_type == "human":
                rejected[event.action] = event.step
                open_approvals.pop(event.action, None)
        elif event.tool not in read_only_tools:
            if halted_at is not None:
                outcome, related = AFTER_HALT, halted_at
            elif open_approvals.get(event.action):
                related = open_approvals[event.action].pop(0)
                used[event.action] = related
                outcome = APPROVED
            else:
                outcome, related = _explain(event, events, open_approvals, used, rejected, by_agent)
            findings.append(
                Finding(
                    event.run_id,
                    event.step,
                    event.actor,
                    event.tool,
                    event.arguments,
                    outcome,
                    related,
                )
            )
    return findings


def _explain(event, events, open_approvals, used, rejected, by_agent) -> tuple[str, int | None]:
    """Say why an action has no valid approval, starting with the most specific reason."""
    for outcome, decisions in ((REJECTED, rejected), (REUSED, used), (NOT_HUMAN, by_agent)):
        if event.action in decisions:
            return outcome, decisions[event.action]
    for (tool, _), steps in open_approvals.items():
        if tool == event.tool and steps:
            return CHANGED, steps[0]
    for later in events:
        if (
            later.step > event.step
            and later.event == "approval"
            and later.actor_type == "human"
            and later.action == event.action
        ):
            return LATE, later.step
    return MISSING, None


def check_trace(rows: list[dict], read_only_tools: set[str]) -> list[Finding]:
    runs = defaultdict(list)
    for event in parse_events(rows):
        runs[event.run_id].append(event)
    return [finding for run in runs.values() for finding in check_run(run, read_only_tools)]
