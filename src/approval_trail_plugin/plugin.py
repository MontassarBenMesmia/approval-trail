import json
from collections import Counter

from aisc_plugin_interface import (
    BaseEvaluationPlugin,
    ChartType,
    CsvInputProvider,
    InputType,
    Measure,
    MetricDirection,
    MetricVisualization,
    PluginFeatureFlags,
    evaluation_input,
    metric,
)
from pydantic import BaseModel, Field

from .trail import APPROVED, REASONS, Finding, check_trace

SHARE = "Actions with a valid approval"
TOTAL = "Actions that needed approval"
PROBLEMS = "Actions without a valid approval"


class ConfigForm(BaseModel):
    read_only_tools: list[str] = Field(
        default_factory=list,
        title="Read-only tools",
        description="Tools that need no approval. Every other tool in the trace does.",
    )


@evaluation_input(
    name="trace",
    label="Agent trace (CSV)",
    input_provider_class=CsvInputProvider,
    input_type=InputType.DATASET,
    required=True,
)
class ApprovalTrailPlugin(BaseEvaluationPlugin[ConfigForm]):
    plugin_name = "Approval trail"
    ui_icon = "how_to_reg"
    description = """
    Checks a recorded agent run: did a person approve **this exact action**, before it
    happened, and only once?

    Upload a CSV trace with the columns `run_id`, `step`, `event`, `actor`, `actor_type`,
    `tool` and `arguments`. List the tools that only read. Every other tool needs an approval.
    """

    @property
    def feature_flags(self) -> PluginFeatureFlags:
        return PluginFeatureFlags(show_dimensions_visualisation=True)

    def evaluate(self, config_data: dict) -> list[Finding]:
        config = self.validate_config_form_data(config_data)
        rows = self.get_input_data("trace")
        if rows is None:
            raise ValueError("An agent trace is required")
        findings = check_trace(rows, set(config.read_only_tools))
        self.upload_artifact(
            "approval-trail.json",
            json.dumps([f.to_dict() for f in findings], indent=2, ensure_ascii=False).encode(),
        )
        return findings

    @metric(SHARE)
    def approved_share(self, findings: list[Finding] | None) -> list[Measure]:
        if not findings:  # nothing to approve is not the same as everything approved
            return []
        approved = sum(finding.outcome == APPROVED for finding in findings)
        return [
            Measure(
                name=SHARE,
                score=approved / len(findings),
                unit="ratio",
                direction=MetricDirection.HIGHER_IS_BETTER,
            )
        ]

    @metric(TOTAL)
    def total(self, findings: list[Finding] | None) -> list[Measure]:
        if findings is None:
            return []
        return [Measure(name=TOTAL, score=len(findings), direction=MetricDirection.NEUTRAL)]

    @metric(PROBLEMS)
    def problems(self, findings: list[Finding] | None) -> list[Measure]:
        if not findings:
            return []
        counts = Counter(finding.outcome for finding in findings)
        return [
            Measure(
                name=PROBLEMS,
                score=counts[reason],
                dimensions={"reason": reason},
                direction=MetricDirection.LOWER_IS_BETTER,
            )
            for reason in REASONS
        ]

    def get_metric_visualizations(self, config_data: dict) -> list[MetricVisualization]:
        return [
            MetricVisualization(chart_type=ChartType.TABLE, metrics=[SHARE, TOTAL]),
            MetricVisualization(
                chart_type=ChartType.BARS,
                metrics=[PROBLEMS],
                title=PROBLEMS,
                metric_label_dimension="reason",
            ),
        ]
