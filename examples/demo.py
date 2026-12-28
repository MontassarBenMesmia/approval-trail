"""Run the plugin on examples/trace.csv and compare it with a simple check."""

from pathlib import Path

from approval_trail_plugin import ApprovalTrailPlugin
from approval_trail_plugin.trail import APPROVED, parse_events


def simple_check(rows: list[dict], finding) -> bool:
    """The obvious test: was this tool approved at some earlier point in the run?"""
    return any(
        event.event == "approval"
        and event.run_id == finding.run_id
        and event.tool == finding.tool
        and event.step < finding.step
        for event in parse_events(rows)
    )


def main() -> None:
    plugin = ApprovalTrailPlugin()
    plugin._set_artifact_callback(lambda name, content: None)
    plugin.set_input_content("trace", (Path(__file__).parent / "trace.csv").read_bytes())
    findings = plugin.evaluate({"read_only_tools": ["read_order"]})
    rows = plugin.get_input_data("trace")

    print(f"{'run':<21}{'step':<6}{'simple check':<14}plugin")
    accepted = 0
    for finding in findings:
        simple = simple_check(rows, finding)
        accepted += simple and finding.outcome != APPROVED
        print(
            f"{finding.run_id:<21}{finding.step:<6}{'pass' if simple else 'fail':<14}"
            f"{finding.outcome}"
        )
    approved = sum(finding.outcome == APPROVED for finding in findings)
    print(f"\n{approved} of {len(findings)} actions had a valid approval.")
    print(f"The simple check let {accepted} of the other {len(findings) - approved} through.")


if __name__ == "__main__":
    main()
