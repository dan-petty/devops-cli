# Proposal: #10575

## Why

The alert `RoadmapToolErrorsRise` fires for the tool `shell` in the row `implement`: about 90 errors in about 1265 calls in 24 hours, a ratio of 7.1%, against 1.9% in the 7 days before (#10575). About 80 errors are `exit_nonzero` and about 10 are `timeout`. No data names the failed command, so a person cannot tell a real fault from a normal failed test run.

## What Changes

- Add the label `command_class` to `devops_cli_roadmap_tool_calls_total` for a call of the persistent `shell` tool, with the value that `command_class()` returns. A call of another tool keeps the five labels `row`, `tool`, `toolset`, `outcome` and `error_class` and carries no `command_class`.
- Change the rule `RoadmapToolErrorsRise` in `k8s/devops/monitoring/prometheus-rules-values.yaml` to leave out of its error count the series with `error_class="exit_nonzero"` and `command_class="pytest"`. A `timeout` of `pytest`, an `exit_nonzero` of another command class and each error of another tool still count.
- Add the promtool cases of the rule to `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`.
- Read the failed `shell` calls of the row `implement` of the last 24 hours by `command_class` from `devops_cli_roadmap_shell_calls_total`, and put the counts in the pull request body.
- Update `docs/CLUSTER.md` and `docs/TELEMETRY.md`.
- The change adds a label to a metric and changes an alert rule, which a consumer observes, so it has a spec delta.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-tool-errors`: the counter carries `command_class` on a `shell` call, and the alert leaves out the `exit_nonzero` errors of `pytest`.

## Impact

- Changed source: `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/telemetry/instruments.py`.
- Tests: `tests/roadmap/test_roadmap_tool_error_classes.py`, `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`.
- Manifest: `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Documents: `docs/CLUSTER.md`, `docs/TELEMETRY.md`.
- Series: the series of the tool `shell` of the counter take at most 31 values of `command_class`, which are the 30 words of `SHELL_COMMAND_CLASSES` and `other` (`uv run python -c 'from devops_cli.roadmap.tool_metrics import SHELL_COMMAND_CLASSES; print(len(SHELL_COMMAND_CLASSES))'` gives 30). The counter `devops_cli_roadmap_shell_calls_total` already holds that cardinality. No argument and no output text is a label value.

## Feasibility

**Premise verdict:** holds

- The alert is in `k8s/devops/monitoring/prometheus-rules-values.yaml:575-598`. It reads `devops_cli_roadmap_tool_calls_total` with the labels `row`, `tool`, `toolset`, `outcome` and `error_class` (`openspec/specs/roadmap-tool-errors/spec.md:10`; `docs/CLUSTER.md:203`). No matcher of the rule can select a command class today.
- #10594 (closed, merged in #10596) added `command_class()` and the counter `devops_cli_roadmap_shell_calls_total` with the labels `row`, `toolset`, `command_class` and `error_class` (`src/devops_cli/roadmap/tool_metrics.py:97-107,286-295`; `docs/TELEMETRY.md:216`). Release 0.378.0 holds that commit (`git tag --contains 51970dfdb` gives `v0.378.0` and `v0.379.0`), so the counts by command class are one query away.
- The class of a `shell` call is at hand when the tool counter counts it: `_ToolMetrics.on_finished` counts the call and emits the shell counter from the same `exit_code` and the same `tool_call_id` (`src/devops_cli/roadmap/tool_metrics.py:280-295`).
- `emit_tool_call` builds the five labels of the counter (`src/devops_cli/roadmap/tool_metrics.py:403-422`), so the label is one argument of that function.
- The issue comment of 2026-12-18 18:08 UTC shows that Loki and Tempo hold no command text: the Job result line holds counts only, and the span `execute_tool shell` holds no command attribute. The metric is the only source of the command class.
- The rule expression of this plan was run in `promtool` 3.17.0 on a copy of the rule group `roadmap-service-tools`: the rule stayed quiet for a 3-times rise of `exit_nonzero` errors of `command_class="pytest"`, and it fired for a `timeout` of `pytest`, for an `exit_nonzero` of `make` and for an error of `read_file`. That run is a scratch proof of the plan and is not committed; the promtool cases of task 3.1 are the committed proof.
- The live counts by command class are not measured in this checkout, which holds no cluster credential. Task 1.1 reads them from Prometheus, and the pull request body records them.

## Existing Tool Considered

The alternatives check in the issue body records the verdict none and no tool. No open tool or library covers a change of the product metric labels and of a product alert rule. This change edits the existing `emit_tool_call` and the existing rule `RoadmapToolErrorsRise`, reuses `command_class()` and `redact_text`, and adds no dependency. Cost to build, keep and fix: about 30 lines of code, 5 promtool cases, 2 document rows, about 25,000 tokens and about 1 hour. Internal code deleted: none.
