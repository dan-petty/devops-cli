# Proposal

## Why

The `incident` row of dan-petty/devops-cli fails in every round since 2026-12-07, and it stops the required-check and revert-on-main triggers of that repository (#9192).

`run_incident_job` reads Alertmanager before it evaluates the repository triggers (`src/devops_cli/roadmap/incident.py:588-603`), so a refused read ends the row. `_run_incident_adapter` makes the first repository of `service.repos` the only reader of the cluster-wide state (`src/devops_cli/roadmap/run.py:1263-1265`), and that repository is dan-petty/devops-cli. The ingress policy of namespace `monitoring` refuses the connection; the commit `1b19da905` (2026-12-07) added only the egress side (`k8s/devops/roadmap-service/networkpolicy-egress.yaml:13-14,45-53`), and the ingress rule is in dan-petty/homelab. While the FailureLedger suspends the row, no trigger of the row runs.

The observed data of the cluster (Prometheus, 2026-12-09):

- `sum by (repo, result) (increase(devops_cli_service_jobs_total{lane="incident"}[1d]))` gives dan-petty/devops-cli `error` 142.6 and `success` 0, and each of the other 8 repositories `error` 0 and `success` 80 to 96.
- The Service log of 8 h holds 48 lines `Roadmap jobs failed: incident: [Errno 111] Connection refused`.
- `devops_cli_service_job_suspended{repo="dan-petty/devops-cli",row="incident",class="ci_infra"}` is 1 for about half of each hour.
- 4 alerts fire for `row="incident"`: `RoadmapServiceJobsFailing`, `RoadmapServiceRoundsPage6h`, `RoadmapServiceRoundsTicket1d` and `RoadmapServiceRoundsTicket3d`.

## What Changes

1. `NO_MODEL_ROWS` gains the row `incident_cluster` beside `incident` (`src/devops_cli/roadmap/run.py:1385-1390`), with `cadence=attrgetter("incident")` and `first_run_due=True`. It evaluates the Alertmanager and the SLO-budget triggers and files or comments on their signals.
2. `_run_incident_cluster_adapter` runs the new row in the first repository of `service.repos` only, as `_run_redeliver_adapter` does (`run.py:1196-1221`). In every other repository it returns before it sends a request.
3. `_run_incident_adapter` (`run.py:1249-1273`) calls `run_incident_job` with `include_global_triggers=False` in every repository, and its first-repository branch leaves.
4. `run_incident_job` gains `include_repo_triggers: bool = True`, which gates the required-check and revert-commit triggers (`incident.py:598-603`). The `incident_cluster` row sets it to `False`.
5. `build_stub_table` (`run.py:1733-1752`) gains the entry `incident_cluster`, the module docstring and the `NO_MODEL_ROWS` docstring name the two rows, and `docs/CLUSTER.md:60` (item 17) names `incident_cluster` in its row list and says that a failed Alertmanager read fails only that row.

An Alertmanager fault then shows as `devops_cli_service_jobs_total{lane="incident_cluster",result="error"}`, with its own ledger entry and its own row alerts. The `incident` row of each repository keeps its 11-minute cadence and evaluates its repository triggers in every round.

No breaking change: the row set of the Service is internal, and the project is pre-1.0.

Rejected: catch the read error inside the `incident` row and return success, because it removes the fault from the row alerts that found it. Rejected: catch the read error, evaluate the repository triggers and raise at the end, because the row still fails each round and the FailureLedger suspends it, so the triggers stop again. Rejected: a circuit breaker around the read, because the repository triggers stay in the row that the read fails. Rejected: a new setting for the cluster row, because both rows read `roadmap.incident`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-incident`: the cluster-wide triggers run in the row `incident_cluster` of the first repository of `service.repos`, and the `incident` row of each repository evaluates its required-check and revert-commit triggers only.
- `roadmap-service-lanes`: the due table holds the row `incident_cluster` beside `incident`, and `build_stub_table` holds an entry for it.

## Impact

- `src/devops_cli/roadmap/run.py`: the row, `_run_incident_cluster_adapter`, `_run_incident_adapter`, the map of `build_stub_table` and two docstrings.
- `src/devops_cli/roadmap/incident.py`: `include_repo_triggers` and the docstring of `run_incident_job`.
- `docs/CLUSTER.md`: item 17, the row list and the sentence about a failed read.
- `tests/roadmap/test_roadmap_incident.py`: the new tests, the two tests that assert the old behavior of the row, and the fake of the adapter test.
- `tests/roadmap/test_roadmap_run_lanes.py`, `tests/roadmap/test_roadmap_run_due_table.py`, `tests/roadmap/test_roadmap_run_job_rows.py`, `tests/roadmap/test_roadmap_status_rows.py` and `tests/support/roadmap_run.py`: the row lists that the new row joins.
- The Service runs one more lane for each repository. `prime_service_counters` (`src/devops_cli/server/counter_series.py:73-159`) primes a series for each lane of `service_lanes()`, so the job, seconds and round counters of the new row need no code.

## Acceptance Criteria

- `uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py` passes, including the test matching `test_*repo_triggers*alertmanager*` and the test matching `test_*incident_cluster*first_repo*`.
- `uv run pytest -n 4 tests/roadmap/` passes, including the row lists of `test_roadmap_run_lanes.py`, `test_roadmap_run_due_table.py`, `test_roadmap_status_rows.py`, `test_roadmap_run_job_rows.py`, `test_roadmap_run_service.py`, `test_roadmap_run_failure_ledger.py`, `test_roadmap_run_row_cadence.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py` and `tests/roadmap/stage/test_roadmap_stage_submit.py`.
- `uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k repo_triggers_survive_alertmanager_connect_error` passes. The test makes `fetch_alertmanager_state` raise `httpx2.ConnectError`. The `incident` row then calls both repository trigger functions and returns success, and the `incident_cluster` row raises. The test proves the fix when Alertmanager refuses, so it does not depend on the live fault. The test `test_incident_cluster_row_files_alertmanager_alert_only_in_first_repo` covers the case when Alertmanager answers.

## Feasibility

Each premise of the issue holds in the tree of this plan (OpenSpec 2.3.0, probes of 2026-12-10):

- `incident.py:588-590` holds the `include_global_triggers` branch around the Alertmanager read, and `incident.py:598-603` holds the two repository trigger calls outside it, so a raised read skips them.
- `run.py:1263-1265` holds the first-repository branch of `_run_incident_adapter`, and `run.py:1267-1272` the `include_global_triggers=False` call of the other repositories.
- `k8s/devops/configmap.yaml:298-300` sets `roadmap.incident.mode: "on"` and `roadmap.incident.alertmanager_url`, and `k8s/devops/roadmap-service/networkpolicy-egress.yaml:45-53` admits TCP 9093 egress to the pods of namespace `monitoring`. No file of this repository holds the ingress rule of that namespace.
- `uv run python -c "from devops_cli.roadmap.run import NO_MODEL_ROWS, DEFAULT_DUE_TABLE, service_lanes; print(len(NO_MODEL_ROWS), len(DEFAULT_DUE_TABLE), len(service_lanes()))"` prints `15 19 19`, so the new row makes them 16, 20 and 20.
- `uv run python -c "from devops_cli.roadmap.run import build_stub_table; print([r.name for r in build_stub_table()])"` prints `['intake']`: a row with no entry in the map is always in a stub table, so the map needs the entry.
- `uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py` passes today: `23 passed in 75.84s`.
- The issue reports 9 repositories in `service.repos`, dan-petty/devops-cli and 8 others. No command of this plan reads the live setting, so that count is unverified here.

## Existing Tool Considered

The alternatives check of 2026-12-09 records `none` with no tool: its 3 searches found no open, maintained library that splits one job row into a cluster-wide row and a per-repository row. The due table already isolates each row, and the FailureLedger suspends and probes each row by itself (`src/devops_cli/roadmap/run.py`, `FailureLedger`), so the change reuses both and adds no library. `pybreaker`, already a dependency, wraps only the failing read, so the repository triggers stay in the failing row.

Cost to build: about 30k tokens and half a day, the figure of the issue. Cost to keep: one row entry, one adapter of 14 lines and one boolean flag, so the upkeep is the review of those three places, about 5k tokens a year. A later library would have to match the row isolation that the due table and the FailureLedger already give.

Internal code that the change deletes: the first-repository branch of `_run_incident_adapter` (`run.py:1263-1272`), which `_run_incident_cluster_adapter` replaces.
