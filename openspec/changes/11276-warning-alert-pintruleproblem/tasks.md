# Tasks

## 1. Read the live pint problem

Kind: other. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`. Changes: none.

- [ ] 1.1 Before any edit, run the query below and write the value of the `problem` label that it returns in the body of the pull request. The analysis of the plan gives `promql/series` for the selector `devops_cli_roadmap_run_last_paused_timestamp_seconds{job="roadmap-sweep"}` (`k8s/devops/monitoring/prometheus-rules-values.yaml:179`). When the live label names another metric of the rule, add no suppression entry to `.pint.hcl` and change no rule: comment on #11276 with the label, the timestamp of the query and the command, and return the item.
  - Verification: `$ uv run devops prometheus query 'pint_problem{name="RoadmapSweepStalled"}'`

## 2. Send the pause gauge with 0 when no pause stops a scheduled run

Kind: behavior. Reads: `src/devops_cli/commands/roadmap_shared.py`, `src/devops_cli/roadmap/pause.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/telemetry/tracer.py`, `tests/telemetry/test_roadmap_sweep_gauges.py`, `tests/commands/test_roadmap_sweep_result_lines.py`, `tests/support/fakes/otlp.py`. Changes: `src/devops_cli/commands/roadmap_shared.py`, `src/devops_cli/telemetry/instruments.py`, `tests/telemetry/test_roadmap_sweep_gauges.py`.

- [ ] 2.1 Write the failing test first in `tests/telemetry/test_roadmap_sweep_gauges.py`. Add `test_a_scheduled_sweep_with_no_pause_sends_a_zero_pause_time`, with the fixtures `keyring_store`, `roadmap_state_valkey`, `shared_valkey`, `config`, `roadmap_store`, `valkey_server`, `web`, `otlp`, `cli` and `monkeypatch`, as `tests/commands/test_roadmap_sweep_result_lines.py:30-52` sets up a sweep: `config(service={"repos": ["example/app"]})`, `FakeValkey(server=valkey_server).set(SENTINEL_KEY, "1")`, one seeded issue and `monkeypatch.setattr(sweep, "SWEEP_ROWS", (row,))` for the row `retitle`. Store no maintenance pause, run `cli("roadmap", "sweep", "--skip-if-paused")`, assert `exit_code == 0` and `otlp.points(LAST_PAUSED) == [({}, 0.0)]`. Do not use `--dry-run`: `record_gauge` records nothing in a dry run (`src/devops_cli/telemetry/tracer.py:1257-1260`). On the base the collector holds no point of the pause gauge, so the test fails. Keep `test_a_paused_sweep_sends_the_time_of_the_pause_and_no_success` (`tests/telemetry/test_roadmap_sweep_gauges.py:105-120`) unchanged: it guards the value that a pause sends, and it passes before and after this change.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_roadmap_sweep_gauges.py` (fails before 2.2, passes after)
- [ ] 2.2 In `_skip_scheduled_run_if_paused` (`src/devops_cli/commands/roadmap_shared.py:28-53`), move the import of `ROADMAP_RUN_LAST_PAUSED_TIMESTAMP` and `emit` (`:46`) above the branch, keep it inside the function so a command without `--skip-if-paused` imports no telemetry module (`:39-40`), and in the branch where `until is None` (`:44-45`) send the gauge with `0.0` before the return. The branch where a pause is in force keeps `datetime.now(UTC).timestamp()` (`:48`). Update the docstring of the helper to say that a run that no pause stops sends 0, so the series exists while no pause is in force. Update the description of `ROADMAP_RUN_LAST_PAUSED_TIMESTAMP` (`src/devops_cli/telemetry/instruments.py:837-841`) with the value 0 for a scheduled run that the pause does not stop. Do not change `read_pause_for_scheduled_run`, the alert rule, `.pint.hcl` or a WorkflowTemplate.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_roadmap_sweep_gauges.py`
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/roadmap_shared.py src/devops_cli/telemetry/instruments.py tests/telemetry/test_roadmap_sweep_gauges.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/roadmap_shared.py src/devops_cli/telemetry/instruments.py`

## 3. Validate the alert rules and the pint configuration

Kind: other. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `.pint.hcl`, `.pre-commit-config.yaml`, `tests/fixtures/prometheus_rules/roadmap_sweep_stalled_tests.yaml`. Changes: none expected.

- [ ] 3.1 Run the offline pint hook and the promtool rule tests. Both pass on this base, and this change changes no rule, so neither command should find a problem. The promtool fixture still asserts `RoadmapSweepStalled` for a stall (`tests/fixtures/prometheus_rules/roadmap_sweep_stalled_tests.yaml:14-60`) and for a pause (`:108-129`). When promtool or pint reports a fault in `k8s/devops/monitoring/prometheus-rules-values.yaml`, fix only that fault, keep the pause condition and the stall condition of `RoadmapSweepStalled`, its selectors and its `for` of 25m, and add no entry to `.pint.hcl`.
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts_every_alert_rule`

## 4. Regenerate the metric table

Kind: documents. Reads: `docs/TELEMETRY.md`, `src/devops_cli/docs/generator.py`. Changes: `docs/TELEMETRY.md`.

- [ ] 4.1 Regenerate the documentation so `docs/TELEMETRY.md:258` states that a scheduled roadmap run that the maintenance pause does not stop sends the gauge with 0. Write no other line of the page by hand.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 5. Integration checks

Kind: other. Reads: `openspec/changes/11276-warning-alert-pintruleproblem/.openspec.yaml`. Changes: none.

- [ ] 5.1 Run the targeted tests, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_roadmap_sweep_gauges.py tests/telemetry/test_telemetry_instruments.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 11276-warning-alert-pintruleproblem --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11276-warning-alert-pintruleproblem` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed, at the earliest 1 hour after the first 5-minute sweep of the new image runs and at the latest 14 days after the release, run `uv run devops prometheus query 'devops_cli_roadmap_run_last_paused_timestamp_seconds{job="roadmap-sweep"}'`, `uv run devops prometheus query 'pint_problem{name="RoadmapSweepStalled"}'` and `uv run devops prometheus query 'ALERTS{alertname="PintRuleProblem",alertstate="firing"}'` and post in one comment on #11276 that the first command returned a sample with the value 0, that the second returned no problem of severity bug or fatal for the rule, and that the third returned no series for the rule.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
