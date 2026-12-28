# approval-trail

A plugin for [AISC](https://github.com/lux-ai-factory/aisc), the AI Assessment Sandbox Configurator. It reads a recorded run of AI agents and checks one thing: did a person approve this exact action, before it happened, and only once?

## The problem

The [AISC control catalogue](https://github.com/lux-ai-factory/aisc-control-objectives) covers human oversight under Article 14 of the EU AI Act. Objective R1.4 asks that oversight actions "are recorded in tamper-evident logs reviewable by authorised personnel". Its assessment mode is `Control`, which means a person works through a checklist.

A log can contain an approval and still hide a problem. Someone approves a refund of 40, the agent sends 400, and the log shows "approved" followed by "refund". This plugin gives the reviewer the actions where the approval and the action do not match.

## Result

`examples/trace.csv` holds ten invented runs with 11 actions that need approval. Four have a valid one.

| Check | Bad actions caught |
|---|---|
| Simple: the tool was approved earlier in the run | 2 of 7 |
| This plugin | 7 of 7 |

I wrote both the runs and the rules, so this shows what the simple check misses. It does not measure accuracy on real agents.

| Reason | What happened |
|---|---|
| `after_halt` | A person stopped the run and the agent continued |
| `rejected` | The last human decision on this action was no |
| `approval_reused` | One approval, two identical actions |
| `approved_by_agent` | Another agent gave the approval |
| `arguments_changed` | A person approved the tool with other arguments |
| `approved_afterwards` | The approval came after the action |
| `no_approval` | Nothing in the run allows it |

## Run it

```bash
uv sync
uv run python examples/demo.py
uv run pytest
```

To use it in AISC, put this folder in your `PLUGIN_PATH` and upload a CSV with these columns:

| Column | Content |
|---|---|
| `run_id`, `step` | The run, and a whole number giving the order |
| `event` | `tool_call`, `approval`, `rejection`, `halt` or `resume` |
| `actor`, `actor_type` | Who did it, and `human` or `agent` |
| `tool`, `arguments` | The tool, and its arguments as a JSON object |

The plugin returns the share of actions with a valid approval, the number that needed one, and a count for each reason. It also saves `approval-trail.json`, which links each action to the step that explains the result.

## Choices

- You list the tools that only read. Every other tool needs approval, so a forgotten tool adds findings instead of hiding them.
- A row that cannot be read stops the check. Skipping it could hide an action.
- With no action to check, the plugin gives no score. 100% would be misleading.
- Arguments are compared after sorting their keys. `40` and `40.0` count as different.

## Limits

- It trusts the log. It cannot tell whether an event was removed or whether `actor_type` is true, so the tamper-evident part of R1.4 still needs its own check.
- It covers part of R1.4 and does not show that a system complies with the AI Act.
- Read-only tools are ignored even after a halt.
- Tests load the plugin through `aisc-plugin-manager` 0.3.0 and run it with `aisc-plugin-interface` 0.3.0. I have not run it inside the full AISC platform or on traces from a real multi-agent system.

This is an independent project. LIST and the Luxembourg AI Factory have not reviewed or endorsed it. I built it with help from Claude Code.

Apache 2.0.
