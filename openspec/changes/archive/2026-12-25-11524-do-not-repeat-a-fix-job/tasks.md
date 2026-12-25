# Tasks

## 1. The lost rule for a no-result fix round

Kind: behavior.

- [x] 1.1 Add tests in `tests/roadmap/test_roadmap_fix_checks_row.py` and `tests/roadmap/test_roadmap_watch_fix_conflict.py` that fail on the base: `is_lost(OUTCOME_NONE, FailureClass.OOM)` is false, `UnitRecord(attempt=2, outcome=OUTCOME_NONE, failure=FailureClass.OOM).goes_on(2)` is false, an outcome `none` with `FailureClass.CI_INFRA`, `FailureClass.NETWORK` or `None` stays lost, a fix-checks round whose pod ended `OOMKilled` records `none` with class `oom` and creates no attempt 2, and a fix-conflict round does the same
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py`
- [x] 1.2 Add tests in `tests/roadmap/test_roadmap_watch_row.py` and `tests/roadmap/test_roadmap_stop_clear.py`: the watch row stops the item of an OOM no-result fix unit with Status Blocked, class `oom` and a stop comment that contains `oom` and `raise_limit`; `implement: retry` clears the stop and starts the OOM unit again, and `UnitRecord.restarted().goes_on(2)` is true
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_stop_clear.py`
- [x] 1.3 Change `is_lost` in `src/devops_cli/roadmap/fix_checks_row.py` so an outcome `none` is lost only when the failure class is `None` or its action in `ACTION_BY_CLASS` is `retry`, and update the module text and the `is_lost` docstring to state the class rule
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_stop_clear.py`
- [x] 1.4 Start no next attempt in the round that reports a Job, and test a first report after the wait of a lost round
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_fix_checks_row.py -k memory`
- [x] 1.5 Give the stop for a conflict the class and the action left of the last fix-conflict round
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py -k memory`

## 2. Documents and alert text

Kind: other.

- [x] 2.1 Update `docs/CLUSTER.md` (**A lost run**, **Fix-checks Jobs**, the `RoadmapFixChecksJobWithoutResult` row), `docs/ROADMAP_WORKFLOW.md` (the fix-round paragraph of **After the push**) and the module text of `src/devops_cli/roadmap/steps/fix_checks.py`: a Job with no result line is lost only with no class or with a class whose action is `retry`; a class such as `oom` ends the unit, and the stop names the class and action left
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Add a 2026-12-25 Status History line to `docs/adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md` recording that a no-result round whose class is not `retry`, such as `oom`, ends its unit
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs_adr_records.py`
- [x] 2.3 Update the description of `RoadmapFixChecksJobWithoutResult` in `k8s/devops/monitoring/prometheus-rules-values.yaml` and its expected descriptions in `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` and `tests/fixtures/prometheus_rules/roadmap_row_pods_tests.yaml` to say that a no-result kill gets the next attempt only when its class is absent or has the action `retry`, and that a class such as `oom` ends the unit
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## Workflow follow-up

- Pending an agent: 7 days after the release, run the Loki query `{service_name="devops-cli-job"} |= "fix_checks" | json | job_extracted="fix_checks" | result="none" | class="oom"` for these 7 days. Count the result lines. For each line, check in the item record or in the fix Jobs that the unit of that head and check got no next attempt, that the item has a stop comment which names `oom` and `raise_limit`, and that a later `implement: retry` started the unit again. Post the count and each exception in one comment on #11524.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
