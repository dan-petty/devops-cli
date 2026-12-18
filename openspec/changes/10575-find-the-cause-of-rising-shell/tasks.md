# Tasks

## 1. Read the failed shell calls by command class

Kind: data. Reads: `docs/TELEMETRY.md`, `docs/CLUSTER.md`. Changes: none.

- [ ] 1.1 Run the two queries of the row `implement` over the last 24 hours and put their results in the pull request body, one line for each command class: `uv run devops prometheus query 'sum by (command_class) (increase(devops_cli_roadmap_shell_calls_total{row="implement", error_class="exit_nonzero"}[24h]))'` and `uv run devops prometheus query 'sum by (command_class) (increase(devops_cli_roadmap_shell_calls_total{row="implement", error_class="timeout"}[24h]))'`. The counter `devops_cli_roadmap_shell_calls_total` is in release 0.378.0; a cluster with no release that holds it answers with an empty result, and the body says so. This task changes no file and decides no other task of this change: the alert change of group 3 stands for a normal failed test run, and a cause of another class is a new issue (design, Open Questions).
  - Verification: `$ uv run devops prometheus query 'sum by (command_class) (increase(devops_cli_roadmap_shell_calls_total{row="implement", error_class="exit_nonzero"}[24h]))'`

## 2. Record the command class on the tool counter

Kind: behavior. Reads: `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/telemetry/instruments.py`, `tests/roadmap/test_roadmap_tool_error_classes.py`. Changes: `tests/roadmap/test_roadmap_tool_error_classes.py`, `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/telemetry/instruments.py`.

- [ ] 2.1 Write the failing tests first in `tests/roadmap/test_roadmap_tool_error_classes.py`. Use `_shell_command_run` (line 750), which runs one `shell` call of the row `implement` and the toolset `coder` through the hooks with a finished event of exit code 1, and `otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)`. Test 1: a `shell` call of `pytest -q tests/secret_path` holds one sample of value 1 with the attributes `row="implement"`, `tool="shell"`, `toolset="coder"`, `outcome="error"`, `error_class="exit_nonzero"` and `command_class="pytest"`, and no attribute holds `secret_path`. Test 2: a call of `read_file` holds the five attributes `row`, `tool`, `toolset`, `outcome` and `error_class` and no `command_class` (the existing assertion at line 119 holds for that tool). Test 3: a `shell` call whose handler raises a `ModelRetry` from a `PermissionError` (as the existing `test_refused_shell_call_emits_refused_outcome_and_class` does for `run_command`) holds `command_class` of its command, with `outcome="refused"` and `error_class="refused"`. On the base, test 1 and test 3 fail because the counter holds no `command_class`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_tool_error_classes.py -k 'command_class or label'` (fails before 2.2, passes after)
- [ ] 2.2 Give the label to the counter in `src/devops_cli/roadmap/tool_metrics.py`. Add the optional argument `command_class: str | None = None` to `emit_tool_call` and put the label into the label dict only when the argument is not None. Give the class through `_ToolMetrics.count(tool, outcome, error_class, command_class=None)`: `on_finished` gives `self.classes.get(tool_call_id, _OTHER_CLASS)`, and `count_raised` gives `self.classes.get(call.tool_call_id)` when the tool is the persistent `shell` tool, else None. Do not change `command_class()`, the class list, the shell counter or `start_run` (its zero sample for the `shell` tool carries no `command_class`). In `src/devops_cli/telemetry/instruments.py`, add to the description of `ROADMAP_TOOL_CALLS_TOTAL` that a call of the persistent `shell` tool carries `command_class`, with the value of the fixed list of the shell counter, and that no argument is a label.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_tool_error_classes.py tests/telemetry/test_telemetry_instruments.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/tool_metrics.py src/devops_cli/telemetry/instruments.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/tool_metrics.py src/devops_cli/telemetry/instruments.py`

## 3. Make the alert ignore the pytest exit_nonzero errors

Kind: behavior. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`. Changes: `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.

- [ ] 3.1 Write the failing promtool cases first in `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`, with `interval: 1h` and the label set of the implement Job (`job="roadmap-implement"`, `instance="roadmap-implement"`, `row="implement"`, `toolset="coder"`, `tool="shell"`). The ok series of each case is `outcome="ok", error_class="none"` with `values: '0+50x168 8400+60x25'`; the error series of each case is `outcome="error"` with `values: '0+1x168 168+3.75x25'`, which gives a baseline of 1.96 % and a 24-hour ratio of 5.88 % (90 errors in 1530 calls), above the 2-times rise, the 10 errors and the 0.05 ratio floors. Case A, `A rise of pytest exit_nonzero errors stays quiet`: the error series holds `error_class="exit_nonzero", command_class="pytest"`, and `alert_rule_test` holds `exp_alerts: []` at `eval_time: 192h` and at `eval_time: 193h`. Case B, `A pytest timeout of the shell tool fires`: the error series holds `error_class="timeout", command_class="pytest"`, and the rule fires at 193h. Case C, `A make exit_nonzero of the shell tool fires`: the error series holds `error_class="exit_nonzero", command_class="make"`, and the rule fires at 193h. Case D, `An error of another tool still fires`: the same two series for `tool="read_file"` without a `command_class` label, and the rule fires at 193h. Case E, `A make exit_nonzero fires beside pytest exit_nonzero errors`: the ok series of the case, the pytest error series of case A, and a `make` error series `0+0.05x168 8.4+4x25`, and the rule fires at 193h. Each firing case holds the `exp_labels` `severity: warning`, `row: implement`, `tool: shell` (or `read_file` for case D) and the two annotations of the rule as they read today. Add a paragraph to the comment at the top of the file that the rule leaves out the `exit_nonzero` errors of `command_class="pytest"`. On the base, case A fails because the rule counts the pytest errors, and cases B to E pass: they guard the rule against a change that also hides a `timeout`, another command class or another tool.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` (fails before 3.2, passes after)
- [ ] 3.2 Change the expression of `RoadmapToolErrorsRise` in `k8s/devops/monitoring/prometheus-rules-values.yaml` (lines 575-598). Each of the four error terms of the expression becomes `sum by (row, tool) (increase(devops_cli_roadmap_tool_calls_total{job=~"roadmap-service|roadmap-.+", outcome=~"error|refused"}[<window>]) unless increase(devops_cli_roadmap_tool_calls_total{job=~"roadmap-service|roadmap-.+", error_class="exit_nonzero", command_class="pytest"}[<window>]))`, with the window `24h` for the two ratio terms and for the error floor, and with `[7d] offset 1d` for the term of the 7-day baseline. Leave the denominators, the floors, the `for: 1h`, the labels and the annotations as they are. Add to the comment above the rule (lines 571-574) that the rule leaves out the `exit_nonzero` errors of `command_class="pytest"`, and that a `timeout`, another command class and another tool still count.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 4. Document the label and the alert

Kind: documents. Reads: `docs/TELEMETRY.md`, `docs/CLUSTER.md`. Changes: `docs/TELEMETRY.md`, `docs/CLUSTER.md`.

- [ ] 4.1 Update the row of `devops_cli_roadmap_tool_calls_total` in `docs/TELEMETRY.md` (line 209) so that it names the label `command_class` of a `shell` call with the same text as the description of the instrument in `src/devops_cli/telemetry/instruments.py`. Update the row of `RoadmapToolErrorsRise` in the alerting table of `docs/CLUSTER.md` (line 203) to say that the rule leaves out the `exit_nonzero` errors of `command_class="pytest"`, and that a `timeout`, another command class and another tool still count. Write the prose in ASD-STE100.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py tests/prometheus/test_k8s_monitoring_alerting.py -k 'document or alerting_table'`

## 5. Integration checks

Kind: other. Reads: `openspec/changes/10575-find-the-cause-of-rising-shell/.openspec.yaml`. Changes: none.

- [ ] 5.1 Run the tests that cover the change together.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_tool_error_classes.py tests/prometheus/test_k8s_monitoring_alerting.py tests/telemetry/test_telemetry_instruments.py`
- [ ] 5.2 Prove that the documents and the change are valid. Both commands pass on the base too.
  - Verification (regression guard): `$ uv run devops docs check && uv run devops openspec validate 10575-find-the-cause-of-rising-shell --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10575-find-the-cause-of-rising-shell` after every task is ticked and the checks pass.
- No issue exists yet for a cause of the failed `shell` commands. A command class other than `pytest` that the query of task 1.1 shows to cause most of the `exit_nonzero` errors is a new issue: file it with the counts and link it in the pull request body (AGENTS.md rule 11). This change fixes no cause.
- Pending an agent: at least 24 hours and at most 48 hours after the release that holds this change is deployed, run `uv run devops prometheus query 'ALERTS{alertname="RoadmapToolErrorsRise", row="implement", tool="shell"}'` and `uv run devops prometheus query 'sum by (command_class) (increase(devops_cli_roadmap_shell_calls_total{row="implement", error_class="exit_nonzero"}[24h]))'`, and post both results in one comment on #10575. The first query returns no series.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
