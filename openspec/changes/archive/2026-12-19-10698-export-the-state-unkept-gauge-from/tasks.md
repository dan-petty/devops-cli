# Tasks

## 1. Set the gauge to 0 for each state record at Service start

Kind: behavior. Reads: `src/devops_cli/server/service.py`, `src/devops_cli/config/constants.py`, `tests/server/test_service_state_unkept.py`, `tests/telemetry/test_service_counter_series.py`. Changes: `src/devops_cli/server/service.py`, `src/devops_cli/config/constants.py`, `tests/server/test_service_state_unkept.py`.

- [x] 1.1 Write the failing tests first in `tests/server/test_service_state_unkept.py`. First test: a Service that starts and writes no state record exposes the series of each `StateRecord` at 0. Build the manager as `tests/telemetry/test_service_counter_series.py:46-61` does (reset `GLOBAL_METRICS`, a `ServiceConfig` of one repository with `GitHubAppConfig(slug="test-bot")` and `lanes={}`, `jobs={}`, a fixed clock, and a `sleep_func` that returns at once), and assert `_series() == {kind.value: 0.0 for kind in StateRecord}`. Second test: a Service whose start fails on a ledger record that is not JSON exposes the series of the ledger at 0, not 1; build the manager with `read_row_state` that calls `FailureLedger(record=bad)` and no `rows_lease`, assert that the construction raises `RoadmapRunError` naming the file, and assert that `_series()["ledger"] == 0.0`. On the base both tests fail: a manager sets no series of the gauge, and `GLOBAL_METRICS.registry.get_sample_value("devops_cli_service_state_unkept", {"record": "ledger"})` returns `None`. Change the docstring of `_series` (`tests/server/test_service_state_unkept.py:45-51`), which says that a record never written has none.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_state_unkept.py` (fails before 1.2, passes after)
- [x] 1.2 Add `prime_state_gauges()` to `src/devops_cli/server/service.py` beside `keep_state_record`, and call it in `ServiceManager.__init__` after `prime_service_counters(...)` (`:996-1000`) and before `if rows_lease is None: self._read_state()` (`:1013-1014`). `prime_state_gauges()` SHALL set `CONST_SERVICE_METRIC_STATE_UNKEPT` to 0.0 once for each member of `StateRecord`, with the label set `{"record": kind}` that `keep_state_record` uses (`:251`), through `GLOBAL_METRICS.set_gauge`. Do not change what `keep_state_record` sets: 1 after a write error, 0 after the next write that works. Say in the docstrings of `prime_state_gauges`, `StateRecord` and `keep_state_record` that the Service sets the gauge to 0 for each record when it starts, so the series exists before the first write of a record. Add no `pint disable` comment and change no alert rule.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_state_unkept.py`
  - Verification: `$ uv run ruff check src/devops_cli/server/service.py tests/server/test_service_state_unkept.py`
  - Verification: `$ uv run mypy src/devops_cli/server/service.py`
- [x] 1.3 Update the comment on `CONST_SERVICE_METRIC_STATE_UNKEPT` (`src/devops_cli/config/constants.py:2042-2043`), which says that the first write of a record creates its series, to say that the Service sets the gauge to 0 for each state record when it starts.
  - Verification: `$ uv run ruff check src/devops_cli/config/constants.py`
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_service_counter_series.py tests/roadmap/test_roadmap_run_state_faults.py tests/server/test_counter_series.py`

## 2. Document the series that exists at Service start

Kind: documents. Reads: `docs/CLUSTER.md`, `docs/TELEMETRY.md`. Changes: `docs/CLUSTER.md`, `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`.

- [x] 2.1 In `docs/CLUSTER.md:55`, state that the Service sets `devops_cli_service_state_unkept` to 0 for each state record when it starts, so its series exists from the start. In the `RoadmapServiceStateUnkept` row of the alerts table (`docs/CLUSTER.md:167`), replace the sentence that says that a restart clears the gauge and the next failed write sets it again with that the Service sets it to 0 for each state record when it starts. Keep the rest of the row, its `15m` and its `warning` severity.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 In the zero-series paragraph of `docs/TELEMETRY.md:95-99`, add that the Service sets the gauge `devops_cli_service_state_unkept` to 0 for each state record at start, so the alert `RoadmapServiceStateUnkept` reads a series before the first write of a record. Write the prose in ASD-STE100.
  - Verification: `$ uv run pre-commit run rumdl-check --hook-stage manual --files docs/CLUSTER.md docs/TELEMETRY.md`
  - Verification: `$ uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/10698-export-the-state-unkept-gauge-from/.openspec.yaml`. Changes: none.

- [x] 3.1 Run the targeted tests, the repository lint target, and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_state_unkept.py tests/telemetry/test_service_counter_series.py tests/telemetry/test_telemetry_instruments.py tests/roadmap/test_roadmap_run_state_faults.py tests/server/test_counter_series.py`
  - Verification: `$ make lint`
  - Verification: `$ uv run devops openspec validate 10698-export-the-state-unkept-gauge-from --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10698-export-the-state-unkept-gauge-from` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed and the new Service pod has been scraped at least once, run `uv run devops prometheus query 'devops_cli_service_state_unkept{job="roadmap-service"}' --json` and `uv run devops prometheus query 'pint_problem{name="RoadmapServiceStateUnkept"}' --json`, and post in one comment on #10698 the result of both: the first holds the series `{job="roadmap-service", record="ledger"}` with the value 0, or 1 while the last write of the record failed, and the second holds no series of the severity `bug` or `fatal`. A `warning` that the series was absent earlier in the range can stay, because `PintRuleProblem` fires for `bug` and `fatal` only.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
