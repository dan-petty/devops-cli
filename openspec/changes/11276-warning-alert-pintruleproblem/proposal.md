# Proposal

## Why

Warning alert `PintRuleProblem` reports a `promql/series` problem of severity bug or fatal for the rule `RoadmapSweepStalled` of the product alerting rules (#11276). `pint` reports a selector of the rule that matches no series in Prometheus.

Cause: the gauge `devops_cli_roadmap_run_last_paused_timestamp_seconds` is sent only when the maintenance pause stops a scheduled roadmap run, so the series `{job="roadmap-sweep"}` that the pause condition of `RoadmapSweepStalled` selects does not exist in Prometheus while no pause is in force.

`_skip_scheduled_run_if_paused` (`src/devops_cli/commands/roadmap_shared.py:28-53`) is the one writer of the gauge, and its `emit` call (`:48`) sits inside the branch that runs only when `read_pause_for_scheduled_run()` returns an end time (`:43-45`). The pause condition of the rule selects that series (`k8s/devops/monitoring/prometheus-rules-values.yaml:179`), and the requirement `openspec/specs/metric-instruments/spec.md:481` states only the case of a pause, so the series exists only while a maintenance window is in force. The alert is quiet now and fires again while the series is absent.

## What Changes

- A scheduled roadmap run that the maintenance pause does not stop sends the gauge `devops_cli_roadmap_run_last_paused_timestamp_seconds` with the value 0, so the series exists while no pause is in force. A run that the pause stops keeps sending the Unix time of the stop.
- The rule `RoadmapSweepStalled` keeps its expression, its selectors, its `for` and its severity: `max(last_over_time(...[1h]))` keeps the newest pause time of the hour beside the 0 values, and `time() - 0` is not less than 900, so a 0 suppresses nothing.
- The description of the instrument (`src/devops_cli/telemetry/instruments.py:837-841`) and the generated table `docs/TELEMETRY.md:258` state the value 0.
- The behavior of a devops command and its OTLP series change, so the change carries a spec delta for the capability `metric-instruments`: one modified requirement.
- No change to `k8s/devops/monitoring/prometheus-rules-values.yaml`, `.pint.hcl`, the pint hook, the promtool fixtures or a threshold.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `metric-instruments`: the requirement "A run that the maintenance pause stops sends the time of the stop" also states that a scheduled roadmap run that the pause does not stop sends the gauge with 0, and one scenario covers that case beside the scenario of a pause.

## Impact

- Source: `src/devops_cli/commands/roadmap_shared.py`, `src/devops_cli/telemetry/instruments.py`.
- Tests: `tests/telemetry/test_roadmap_sweep_gauges.py`.
- Documents: `docs/TELEMETRY.md`, which `uv run devops docs generate` writes from `INSTRUMENTS`.
- No change to `k8s/`, `.pint.hcl`, the alert thresholds, `src/devops_cli/config/settings.py` or a WorkflowTemplate. No new dependency, setting, manifest or egress.

## Feasibility

**Premise verdict:** holds

- The alert names the rule `RoadmapSweepStalled` and the problem `promql/series` (#11276). The rule is at `k8s/devops/monitoring/prometheus-rules-values.yaml:171-186` and its pause condition is at `:179`.
- The pause gauge has one writer: `grep -rn "ROADMAP_RUN_LAST_PAUSED_TIMESTAMP" src/` returns the definition (`src/devops_cli/telemetry/instruments.py:837`), the `INSTRUMENTS` entry (`:1373`), the `__all__` entry (`:1657`), and the import and the one `emit` call of `src/devops_cli/commands/roadmap_shared.py:46-48`. That `emit` is inside the `until is not None` branch of `_skip_scheduled_run_if_paused` (`roadmap_shared.py:43-48`); a run that no pause stops returns at `:44-45` and sends no point.
- `tests/telemetry/test_roadmap_sweep_gauges.py:105-120` shows the point of the pause gauge arriving only when a pause stops the sweep, and `:50-102`, which run with no pause, show the success gauge only.
- The two other selectors of the rule have a series. `devops_cli_service_triggers_total{job="roadmap-service"}` is primed at 0 for each repository and source when the Service starts (`src/devops_cli/server/counter_series.py:197-204`), and the Service's `/metrics` is scraped with `job="roadmap-service"`. `devops_cli_roadmap_sweep_last_success_timestamp_seconds{job="roadmap-sweep"}` is sent by a sweep pod at the end of a complete sweep (`src/devops_cli/roadmap/sweep.py:343`), and CronWorkflow `roadmap-sweep` runs every 5 minutes (`k8s/devops/cronworkflow-roadmap-sweep.yaml:13-14`). A rule over an absent success series would fire `RoadmapSweepStalled` for every repository after 25 minutes, and the timeline of #11276 holds no such alert.
- The check that reports the problem is a live query only: `pint --offline --no-color lint k8s/devops/monitoring/prometheus-rules-values.yaml` (pint 0.90.0) reports 111 warnings and 48 information problems, and none of them names `promql/series` or `RoadmapSweepStalled`. The hook `uv run pre-commit run pint --hook-stage manual --all-files` passes on this base. This checkout holds no Prometheus credential, so this plan cannot read the live `pint_problem` label: task 1.1 of the pull request reads it and records it, and the agent check after the release confirms the fix.
- `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts_every_alert_rule` passes on this base (1 passed).
- The snapshot of this run holds no merged change that names `PintRuleProblem`, and no open item of the snapshot names the pause gauge: `grep -c "last_paused" issue-index.jsonl` prints 0.
- One pull request; no dependency.

## Existing Tool Considered

pint (`cloudflare/pint`, https://github.com/cloudflare/pint) is the maintained linter of the alternatives check of 2026-12-24, whose verdict is `none`. pint is the tool that reports the `promql/series` problem, and the repository already runs it in the hook `pint (product alert rules)` (`.pre-commit-config.yaml:352-358`). pint lints and reports the rules; it sets no application gauge, so no tool covers this need. The change reuses `emit` (`src/devops_cli/telemetry/instruments.py:1448-1465`) and builds no tool. Cost to build and test this change: about 6,000 tokens; to keep and fix it: about 500 tokens each month; elapsed time: about half a day. Internal code deleted: none.
