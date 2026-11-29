# Proposal: #5179 — Count tool call errors by class for each workflow

## Why
`devops_cli_roadmap_tool_calls_total` counts only the stage planner (`stage`) and verifier (`stage_verify`), with labels `tool`, `row`, `toolset`, and `outcome` (`ok`, `empty`, `error`). The implement runner writes `Tool call:` log lines without a Prometheus metric or exit status on nonzero shell commands, while `refine`, `alternatives`, `fix_plan`, `fix_checks`, and the stage agent emit no tool call metrics at all. There is no closed `error_class` label, no join between attempt result lines and failing tools, no tool error summary in `devops roadmap eval grades`, and no alert when a tool error rate spikes.

## What Changes
- Extend `devops_cli_roadmap_tool_calls_total` in `src/devops_cli/telemetry/instruments.py` and `src/devops_cli/roadmap/tool_metrics.py` with the fifth label `error_class` using the closed 8-value enum `ToolErrorClass`: `none`, `refused`, `exit_nonzero`, `timeout`, `output_cap`, `invalid_args`, `model_error`, and `cli_usage`, plus `ToolOutcome.REFUSED = "refused"`.
- Count invalid tool arguments at validation via pydantic-ai `Hooks(tool_validate_error=...)` in both `src/devops_cli/roadmap/refine/refine_investigation.py` and `src/devops_cli/roadmap/implement/implement_tool_log.py` rather than reading `RetryPromptPart`.
- Emit `devops_cli_roadmap_tool_calls_total` from every roadmap workflow that gives tools to a model: `stage` (`ToolboxClient` and `stage_agent`), `stage_verify` (`ToolboxClient`), `fix_plan` (`ToolboxClient` on `fix_plan` / `fix_plan_review`), `refine` (`investigate`), `alternatives` (`investigate`), `implement` (`ToolCallLog`), and `fix_checks` (`ToolCallLog` in `run_fix_step`).
- Classify `implement` / `fix_checks` shell refusals as `outcome="refused"` / `error_class="refused"`, nonzero shell exit statuses as `outcome="error"` / `error_class="exit_nonzero"` while including `exit <status>` on `Tool call:` log lines, output caps as `output_cap`, timeouts as `timeout`, invalid arguments as `invalid_args`, model errors as `model_error`, and `devops` usage errors (#4973 / `usage_errors.py`) as `cli_usage`.
- Track `tool_calls`, `tool_errors`, `tool_error_top`, and `tool_error_class` on `AttemptContext` (`src/devops_cli/roadmap/job_result.py`) and propagate implement runner tool stats from runner reports to `implement_submit`.
- Extend `devops roadmap eval grades` (`src/devops_cli/roadmap/job_grade_report.py`) to query tool calls and tool errors from result lines, display per-tool and per-version error rates beside each workflow grade, and list the top 3 failing tools with their error classes and attempt failure classes for workflows graded under 80.
- Add Prometheus alert rule `RoadmapToolErrorsRise` to `k8s/devops/monitoring/prometheus-rules-values.yaml`, unit tests in `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`, and metric/alert docs in `docs/TELEMETRY.md`, `docs/CLUSTER.md`, and `docs/roadmap/job-success.md`.

## Capabilities
### New Capabilities
- `roadmap-tool-errors`: Emit closed-class `devops_cli_roadmap_tool_calls_total` counts across every tool-using roadmap workflow, record attempt tool error fields on job result lines, render tool error rates and failing tools in `devops roadmap eval grades`, and alert on error rate spikes via `RoadmapToolErrorsRise`.

## Impact
- Telemetry instruments and metric emitters (`src/devops_cli/telemetry/instruments.py`, `src/devops_cli/telemetry/usage_errors.py`, `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/roadmap/agent_run.py`).
- Roadmap workflows and runners (`stage`, `refine`, `alternatives`, `fix_plan`, `fix_checks`, `implement`).
- Job result logging (`src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/implement/implement_report.py`, `implement_submit.py`).
- Job grade report queries and rendering (`src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/lang/en/messages.py`).
- Prometheus alerting rules (`k8s/devops/monitoring/prometheus-rules-values.yaml`), rule tests (`tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`), and docs.

## Feasibility
Verified against `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/roadmap/implement/implement_tool_log.py`, `src/devops_cli/telemetry/usage_errors.py`, `src/devops_cli/roadmap/refine/refine_investigation.py`, and `k8s/devops/monitoring/prometheus-rules-values.yaml`. Existing `ROADMAP_TOOL_CALLS_TOTAL`, `AttemptContext`, `Hooks(tool_validate_error=...)`, `usage_errors.record_usage_error`, and `job_grade_report` LogQL queries (`LokiFake`) provide direct extension seams without new external dependencies.

## Existing Tool Considered
The alternatives check found no open tool that supplies the closed `error_class` label across roadmap workflows, the result-line join, the grade report section, and the `promtool` alert rule. Extending existing telemetry, result logging, grade reporting, and Prometheus rule definitions avoids split series and fits in an estimated 300,000 tokens and 7 hours elapsed.
