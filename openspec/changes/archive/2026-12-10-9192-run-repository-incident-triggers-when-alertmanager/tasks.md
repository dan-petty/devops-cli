# Tasks

## 1. The incident row keeps its repository triggers (behavior)

- [x] 1.1 Write the tests in `tests/roadmap/test_roadmap_incident.py`. Add four tests. First, `test_incident_repo_triggers_survive_alertmanager_connect_error`: the `incident` row of `service.repos[0]` calls `evaluate_required_check_triggers` and `evaluate_revert_commit_triggers` and returns a success outcome while `fetch_alertmanager_state` raises `httpx2.ConnectError`, and the `incident_cluster` row of the same repository raises. Second, `test_incident_cluster_row_sends_no_request_outside_first_repo`. Third, `test_incident_row_sends_no_alertmanager_request`. Fourth, `test_incident_cluster_row_skips_repo_triggers`. Let the fake `_fake_run_incident_job` of `test_run_incident_adapter_skips_empty_repo_and_delegates` (line 661) take `**_: Any`, because the adapter passes a keyword argument. Rewrite `test_incident_row_files_alertmanager_alert_only_in_first_repo` (lines 972-1009) as `test_incident_cluster_row_files_alertmanager_alert_only_in_first_repo`. This test runs the `incident_cluster` row for `_REPO` and for `_SECOND_REPO` and expects one issue POST, to `_REPO`. Drop the expectation of an Alertmanager issue in `_REPO` from `test_incident_row_keeps_per_repo_triggers_for_second_repo` (lines 1012-1077). That test keeps the revert-commit issue of `_SECOND_REPO`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k "repo_triggers or incident_cluster or alertmanager_request or keeps_per_repo"`
- [x] 1.2 Add `include_repo_triggers: bool = True` to `run_incident_job` in `src/devops_cli/roadmap/incident.py` and gate the calls of `evaluate_required_check_triggers` and `evaluate_revert_commit_triggers` (lines 598-603) with it; in `src/devops_cli/roadmap/run.py` add the row `incident_cluster` after `incident` in `NO_MODEL_ROWS` and the adapter `_run_incident_cluster_adapter`, pass `include_global_triggers=False` from `_run_incident_adapter` in every repository and delete its first-repository branch, add `"incident_cluster": "incident_cluster" in r` to the map of `build_stub_table`, and name the two incident rows and the two flags in the docstrings of `run_incident_job`, of the module and of `NO_MODEL_ROWS`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py`

## 2. The tests that hold the row names name the cluster row (test-only)

- [x] 2.1 Add `incident_cluster` after `incident` to `DEFAULT_JOB_NAMES` (`tests/support/roadmap_run.py:516-533`) and to the row lists of `tests/roadmap/test_roadmap_run_lanes.py` (lines 386-388, 408-411, 471-474 and 492-495), `tests/roadmap/test_roadmap_run_due_table.py:467`, `tests/roadmap/test_roadmap_status_rows.py:56-72` and `tests/roadmap/test_roadmap_run_job_rows.py:110-112`. Also add the entry `"incident_cluster": (1, 0)` after `"incident"` to the expected-count dict of `tests/roadmap/test_roadmap_status_rows.py:170-182`, because line 163 builds the actual dict from `STATUS_ROW_NAMES`. The loops at lines 255 and 266 follow `STATUS_ROW_NAMES`, so they need no edit.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_lanes.py tests/roadmap/test_roadmap_run_due_table.py tests/roadmap/test_roadmap_status_rows.py tests/roadmap/test_roadmap_run_job_rows.py`
- [x] 2.2 Add `incident_cluster` after `incident` to the row lists of `tests/roadmap/test_roadmap_run_service.py:84-104`, `tests/roadmap/test_roadmap_run_failure_ledger.py:152-167`, `tests/roadmap/implement/test_roadmap_implement_submit.py:185-201` and `tests/roadmap/stage/test_roadmap_stage_submit.py:280-295`, and read the section `incident` for the row `incident_cluster` in `tests/roadmap/test_roadmap_run_row_cadence.py:88-103`, which asks `getattr(roadmap, row.name)` and finds no `roadmap.incident_cluster`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_service.py tests/roadmap/test_roadmap_run_failure_ledger.py tests/roadmap/test_roadmap_run_row_cadence.py tests/roadmap/implement/test_roadmap_implement_submit.py tests/roadmap/stage/test_roadmap_stage_submit.py`

## 3. The document lists the cluster row (documents)

- [x] 3.1 Add `incident_cluster` after `incident` to the row list of item 17 of `docs/CLUSTER.md` (line 60) and add the sentence that `incident` evaluates the required-check and revert-commit triggers of its repository while `incident_cluster` evaluates the Alertmanager alerts and the SLO budgets in the first repository of `service.repos` only, so a failed Alertmanager read fails only the cluster row.
  Verification: `$ uv run devops docs check`
- [x] 3.2 Change `incident row` to `incident_cluster row` in the comment of `k8s/devops/configmap.yaml` (line 297), of `k8s/devops/configmap-sandbox.yaml` (line 294) and of `k8s/devops/roadmap-service/networkpolicy-egress.yaml` (line 14), because the row `incident_cluster` now polls Alertmanager. The edit is a comment edit and touches no key.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_configmap.py`

## 4. The whole change passes the checks (integration)

- [x] 4.1 Run the lint target of the repository.
  Verification: `$ make lint`
- [x] 4.2 Run the roadmap test folder, so that the new row and the row lists agree.
  Verification: `$ uv run pytest -n 4 tests/roadmap/`

## Workflow follow-up

- Pending a person: merge the pull request, so that the release publishes the Service image and Argo CD Image Updater pins the new digest.
- Pending an agent: after the release reaches the cluster, run `uv run devops prometheus query 'sum(increase(devops_cli_service_jobs_total{lane="incident",repo="dan-petty/devops-cli",result="success"}[1h]))'` and `uv run devops prometheus query 'sum(increase(devops_cli_service_jobs_total{lane="incident",result="error"}[1d]))'`, and post both values in one comment on the issue: the first above 0, and the second 0 when GitHub has no fault.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
