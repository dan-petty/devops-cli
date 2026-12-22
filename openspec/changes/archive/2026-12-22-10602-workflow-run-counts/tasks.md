# Tasks

## 1. Behavior

- [x] 1.1 Read `counts` output parameter in `_listed_workflow` and write validated `RunCounts` in `run_record._end_fields`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_run_record.py -q`
- [x] 1.2 Declare `counts` output parameter (`default: ""`) on the four Service WorkflowTemplates
  - Verification: `$ kubectl kustomize k8s/devops | kubeconform -strict -ignore-missing-schemas`

## 2. Documents

- [x] 2.1 Verify mypy and ruff pass
  - Verification: `$ uv run mypy --strict src/devops_cli/k8s/cluster_job_api.py src/devops_cli/roadmap/run_record.py`
