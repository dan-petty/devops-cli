# Design

## Context

See `proposal.md` - Why. The gauge `devops_cli_roadmap_run_last_paused_timestamp_seconds` is an entry of `INSTRUMENTS` (`src/devops_cli/telemetry/instruments.py:837-841`) with the unit `s` and no attribute of its own; the `job` label comes from the resource attributes of the pod that sends it.

Its one writer is `_skip_scheduled_run_if_paused` (`src/devops_cli/commands/roadmap_shared.py:28-53`). The helper returns at `:39-40` when the caller passes no `--skip-if-paused`, reads the pause with `read_pause_for_scheduled_run()` at `:43`, and returns at `:44-45` when no pause is in force. The one `emit` call is at `:48`, inside the branch that a pause stops, so a scheduled run with no pause sends no point and the series never exists outside a maintenance window.

The pause condition of `RoadmapSweepStalled` selects `devops_cli_roadmap_run_last_paused_timestamp_seconds{job="roadmap-sweep"}` at `k8s/devops/monitoring/prometheus-rules-values.yaml:179` and suppresses the alert while `time() - max(last_over_time(...[1h])) < 900`. When no series exists, the condition gives an empty vector and suppresses nothing, which is the same result as a value of 0. `pint` still reports `promql/series`, because pint reads the series of the live Prometheus.

Eleven WorkflowTemplates pass `--skip-if-paused` to their roadmap command: `grep -rln "skip-if-paused" k8s/devops/ | wc -l` prints 11. Each of them sends one point of the gauge in the pause case today, and would send one point in the other case with this change.

## Goals / Non-Goals

**Goals:**

- Every scheduled roadmap run that passes `--skip-if-paused` sends the pause gauge: the Unix time of the stop when the pause stops it, and 0 when it does not.
- Keep the alert `RoadmapSweepStalled`: its selectors, its expression, its `for` of 25m and its severity `warning`.
- Keep the point that a pause sends today: the Unix time of the stop, and no point of the success gauge.
- Keep the rule, the pint configuration and the thresholds unchanged.

**Non-Goals:**

- Change `k8s/devops/monitoring/prometheus-rules-values.yaml`, `.pint.hcl`, the pint hook or a promtool fixture.
- Add a writer for the gauge in the Service, in a row or in another command.
- Change the value that a pause sends, or the lookback of the rule.
- Address another `PintRuleProblem` item, such as the open #10882.

## Decisions

### D1: Send the gauge with 0 in the no-pause branch of the helper

`_skip_scheduled_run_if_paused` sends `ROADMAP_RUN_LAST_PAUSED_TIMESTAMP` with `0.0` in the branch where `until is None`, before the return (`src/devops_cli/commands/roadmap_shared.py:44-45`), and keeps `datetime.now(UTC).timestamp()` in the branch where the pause stops the run (`:48`). The import of the instrument and of `emit` stays inside the function, above the branch, so a command without `--skip-if-paused` imports no telemetry module (`:39-40`).

The helper is the one place that reads the pause of a scheduled run and the one writer of the gauge. A run that the caller did not mark as scheduled (`:39-40`) keeps sending nothing, so a workstation sweep adds no series.

### D2: The value is 0, not the time of the run

The rule computes `time() - max(last_over_time(devops_cli_roadmap_run_last_paused_timestamp_seconds{job="roadmap-sweep"}[1h])) < 900` (`k8s/devops/monitoring/prometheus-rules-values.yaml:179`). With 0 as a sample, `time() - 0` is about 1.7e9, which is not less than 900, so the vector of the pause condition stays empty and the alert is quiet as it is with no series. A real pause time stays the maximum of the hour while the 0 samples follow it, so the condition still suppresses the alert during the pause and for 15 minutes after the last stop, which is the behavior today.

The current time as the value would freeze the alert quiet for 15 minutes at each scheduled run, and `tests/fixtures/prometheus_rules/roadmap_sweep_stalled_tests.yaml:108-129` shows that suppression.

### D3: The rule, the pint configuration and the thresholds stay

The rule already gives the correct result for an absent series, and the requirement `openspec/specs/roadmap-service-alerts/spec.md:612` pins its selector `devops_cli_roadmap_run_last_paused_timestamp_seconds` for `job="roadmap-sweep"`. The series now exists, so the rule, `.pint.hcl` and the Alertmanager route need no change. The change adds no suppression entry of pint, because an entry would hide the finding of a series that a later change stops sending.

### D4: Update the metric requirement and the metric description

The delta MODIFIES the requirement "A run that the maintenance pause stops sends the time of the stop" of `openspec/specs/metric-instruments/spec.md:480-486`: a MODIFIED block replaces the whole requirement, so the delta holds the whole existing text and the existing scenario "A pause stops the sweep", and adds the sentence about the value 0 and the scenario "The pause does not stop a scheduled run". `metric-instruments` holds 48 requirements (`grep -c "^### Requirement:" openspec/specs/metric-instruments/spec.md` prints 48), so the capability stays under the limit of 80.

`docs/TELEMETRY.md:258` is generated from the descriptions of `INSTRUMENTS` (`src/devops_cli/docs/generator.py:1487-1500`), so the change updates the description of the instrument in `src/devops_cli/telemetry/instruments.py:837-841` and regenerates the page with `uv run devops docs generate`.

### D5: The test runs the command, not a dry run

`record_gauge` returns before it records a value when the invocation is a dry run (`src/devops_cli/telemetry/tracer.py:1257-1260`), so `devops roadmap sweep --skip-if-paused --dry-run` sends no point and cannot show the gap. The test runs `devops roadmap sweep --skip-if-paused` with no pause in force, with the stubs of the row tests: `config(service={"repos": ["example/app"]})`, `FakeValkey(server=valkey_server).set(SENTINEL_KEY, "1")`, a store with one issue, and `monkeypatch.setattr(sweep, "SWEEP_ROWS", (row,))` for the row `retitle`, as `tests/commands/test_roadmap_sweep_result_lines.py:30-52` does. It reads the points of the gauge with `otlp.points(LAST_PAUSED)` (`tests/support/fakes/otlp.py`), the reader that `tests/telemetry/test_roadmap_sweep_gauges.py:105-120` uses, and asserts `[({}, 0.0)]`.

## Rejected alternatives

- **Add a pint suppression entry for the series.** `.pint.hcl:1-3` holds one `parser` block, and the hook runs `pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` (`.pre-commit-config.yaml:352-358`). An offline run makes no series query: `pint --offline --no-color lint k8s/devops/monitoring/prometheus-rules-values.yaml` (pint 0.90.0) reports 111 warnings and 48 information problems, and none of them names `promql/series`. The entry would hide the report and leave the series absent, so a later change that stops sending the gauge would stay unseen.
- **Send the current time instead of 0.** The condition at `k8s/devops/monitoring/prometheus-rules-values.yaml:179` would hold `time() - time_of_run < 900` for 15 minutes after each run, so `RoadmapSweepStalled` could not fire while the 5-minute CronWorkflow (`k8s/devops/cronworkflow-roadmap-sweep.yaml:13-14`) runs; `tests/fixtures/prometheus_rules/roadmap_sweep_stalled_tests.yaml:116-118` shows that a fresh pause time keeps the alert quiet.
- **Send the 0 only from `sweep_cmd`.** `src/devops_cli/commands/roadmap_jobs.py:1546` is where the sweep passes the flag, but the read of the pause is the helper (`src/devops_cli/commands/roadmap_shared.py:43`), which eleven WorkflowTemplates reach (`grep -rln "skip-if-paused" k8s/devops/ | wc -l` prints 11). The gauge would then have a series for the sweep and none for the other ten, and a rule over one of them would report `promql/series`.
- **Remove the pause condition of the rule.** The requirement `openspec/specs/roadmap-service-alerts/spec.md:612` states that the alert does not count the time in which the last pause value is less than 15 minutes old, so the alert would fire during a maintenance window.
- **Publish the pause time from the Service.** The pause record `roadmap:pause` holds only the UTC end time (`src/devops_cli/roadmap/pause.py:61-72`), so the Service has no time of the stop to publish, and the requirement of `openspec/specs/roadmap-service-alerts/spec.md:612` pins the job `roadmap-sweep`.

## Risks / Trade-offs

- Eleven new series appear, one for each WorkflowTemplate that passes `--skip-if-paused`, with one sample per run. One of them is the series that `RoadmapSweepStalled` reads. That stays inside the budget of 150 OTLP series of a short pod (`openspec/specs/telemetry-series-budget/spec.md:9-10`).
- The value 0 is not a Unix time of a stop. `docs/TELEMETRY.md:258` states what 0 means, and the rule reads the maximum of the hour, so a real stop beside the 0 samples still wins.
- The live `promql/series` problem is not reproducible in this checkout, because pint here runs offline and the checkout holds no Prometheus credential. Task 1.1 of the pull request records the live problem label, and the agent check after the release confirms the series and the alert.

## Open Questions

- The label of the live `pint_problem{name="RoadmapSweepStalled"}` series was not read when this plan was written. Task 1.1 reads it and writes it in the pull request. The reason of the analysis above is that the label names `devops_cli_roadmap_run_last_paused_timestamp_seconds` for `job="roadmap-sweep"`. When it names another selector of the rule, the pull request adds no suppression entry: it comments the label and its evidence on #11276 and returns the item.
- The open item #10882 names another rule, `BrainCapRefusals`, for the same `PintRuleProblem` alert. This change does not address it.
