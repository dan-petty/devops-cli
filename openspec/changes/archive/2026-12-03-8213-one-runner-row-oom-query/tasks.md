# Tasks

## 1. One runner row

Kind: behavior. Code.

Changes: `src/devops_cli/roadmap/implement/implement_size.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/roadmap/fix_checks_row.py`, `src/devops_cli/roadmap/job_launcher.py`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `tests/roadmap/implement/test_roadmap_implement_size.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`, `tests/roadmap/implement/test_roadmap_implement_deadline.py`, `tests/roadmap/test_roadmap_watch_fix_conflict.py`, `tests/roadmap/test_roadmap_pause.py`.

- [x] 1.1 Change the tests: the table has one row of 4 CPUs and 11Gi with the sample of Job 8122 and the peak 8.80 GB, the module has no `plan_file_count`, `runner_size`, `is_plan_path` or `SMALL_PLAN_MAX_FILES`, and a plan of few files and a plan of many files give the same Job
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_size.py tests/roadmap/implement/test_roadmap_implement_submit.py`
- [x] 1.2 Delete the small row, the plan count and `runner_size`, and give `RUNNER_SIZES[0]` to the implement, fix-checks and fix-conflict Jobs
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement tests/roadmap/test_roadmap_watch_fix_conflict.py tests/roadmap/test_roadmap_pause.py`
- [x] 1.3 Make the admission policy admit 4 CPUs with 11Gi for `agent` and no other size
  - Verification: `$ pre-commit run --files k8s/devops/roadmap-service/admissionpolicy.yaml`

## 2. The review query

Kind: behavior. Code.

Changes: `src/devops_cli/roadmap/project_review/catalog.yaml`, `tests/roadmap/project_review/test_review_catalog.py`.

- [x] 2.1 Add a test with `promtool test rules` for `prometheus.oom_kills_devops`: an init container and a container of namespace `devops` are in the answer, and a container of another namespace is not
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_catalog.py -k oom_kills`
- [x] 2.2 Change the query to `or` over `kube_pod_init_container_status_terminated_reason` and `kube_pod_container_status_terminated_reason` in a subquery `[{range}:5m]`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_catalog.py`

## 3. Documents

Kind: other. Documents.

Changes: `docs/CLUSTER.md`.

- [x] 3.1 Say in `docs/CLUSTER.md` that the table has one row of 4 CPUs and 11Gi, with the measure of Job 8122
  - Verification: `$ uv run devops docs check`
