import json
import sys
from pathlib import Path

import pytest
from aisc_plugin_manager import Loader

ROOT = Path(__file__).parents[1]
TRACE = (ROOT / "examples" / "trace.csv").read_bytes()


@pytest.fixture
def plugin(monkeypatch):
    """Load the plugin the way AISC does: found on disk by its own plugin manager."""
    monkeypatch.setattr("aisc_plugin_manager.loader.DevpiClient.list_packages", lambda self: {})
    monkeypatch.setattr(sys, "path", [p for p in sys.path if Path(p) != ROOT / "src"])
    loader = Loader(str(ROOT.parent), "http://localhost", "root/none")
    return loader.load_plugin("approval-trail-plugin", "ApprovalTrailPlugin", "0.1.0")


def run(plugin, config, content=TRACE):
    artifacts = {}
    plugin._set_artifact_callback(artifacts.__setitem__)
    plugin.set_input_content("trace", content)
    return plugin.export_metrics(plugin.evaluate(config)), artifacts


def test_measures_on_the_example_trace(plugin):
    measures, artifacts = run(plugin, {"read_only_tools": ["read_order"]})
    scores = {(m.name, (m.dimensions or {}).get("reason")): m.score for m in measures}
    assert scores.pop(("Actions that needed approval", None)) == 11
    assert scores.pop(("Actions with a valid approval", None)) == pytest.approx(4 / 11)
    assert len(scores) == 7 and set(scores.values()) == {1}

    findings = json.loads(artifacts["approval-trail.json"])
    changed = next(f for f in findings if f["outcome"] == "arguments_changed")
    assert (changed["run_id"], changed["step"], changed["related_step"]) == ("changed-amount", 3, 2)


def test_a_tool_nobody_listed_is_counted(plugin):
    measures, _ = run(plugin, {})
    total = next(m for m in measures if m.name == "Actions that needed approval")
    assert total.score == 14


def test_a_trace_without_actions_gets_no_score(plugin):
    header = TRACE.splitlines()[0]
    approval_only = header + b"\nr,1,approval,boss,human,refund,{}\n"
    measures, _ = run(plugin, {}, approval_only)
    assert [(m.name, m.score) for m in measures] == [("Actions that needed approval", 0)]


def test_contract_details(plugin):
    assert plugin.export_metrics(None) == []
    assert plugin.get_config_form_schema()["properties"]["read_only_tools"]["type"] == "array"
    shown = {name for v in plugin.get_metric_visualizations({}) for name in v.metrics}
    assert shown == set(plugin.get_metrics())
    with pytest.raises(ValueError, match="trace is required"):
        plugin.evaluate({})
