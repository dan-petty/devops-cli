# Tasks

## 1. Tests first

Kind: behavior.

- [x] 1.1 Move the tests of `run-job`, `roadmap implement --item` and the Job part of `browser-check` to `FakeCluster`, `ProcessFake` and the `clock` fixture. Add the tests of the call bound, the newest pod, a stream error, a read error, the Status message and the context.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_run_job.py tests/roadmap/implement/test_roadmap_implement_outside.py tests/commands/k8s/test_k8s_browser_check.py tests/k8s/test_k8s_cluster_job_api.py`

## 2. The Kubernetes client

Kind: behavior.

- [x] 2.1 Give `ClusterJobs` a context, a call bound, the Status message, `newest_pod` and `follow_log`. Move `call_errors` and `described_call_error` to `k8s/api.py`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py tests/k8s/test_lease.py`
- [x] 2.2 Change `cluster_jobs.py` and `browser_check.py` to call the API through `ClusterJobs` and `poll`, and delete `FakeJobs`.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s tests/roadmap/implement/test_roadmap_implement_outside.py tests/k8s`

## 3. Documents

Kind: documents.

- [x] 3.1 Fix `docs/CLUSTER.md`, `HELP.k8s.run_job_dry_run` and `HELP.k8s.run_job_start_timeout`, delete `MESSAGES.k8s.job_not_started`, and generate `docs/commands/k8s.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The test `test_an_exported_dry_run_wins_over_confirm` keeps its patch of `roadmap_jobs.is_dry_run`. A later issue decides whether an exported dry run with `--confirm` is refused or wins.

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
