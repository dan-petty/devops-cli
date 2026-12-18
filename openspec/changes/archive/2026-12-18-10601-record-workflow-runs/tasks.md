# Tasks

## 1. Record the Workflow runs

Kind: behavior. Reads: `src/devops_cli/roadmap/run_record.py`, `src/devops_cli/k8s/cluster_job_api.py`, `tests/roadmap/test_run_record.py`. Changes: the same files and the 4 submit modules.

- [x] 1.1 Write the failing tests first in `tests/roadmap/test_run_record.py`: a start record from a scoped intake Workflow, and the end and `gone` of a Workflow after the reconcile.
  - Verification: `$ uv run pytest tests/roadmap/test_run_record.py -k workflow`
- [x] 1.2 Add the `created` callback, `workflow_start_recorder`, the 5 call sites and the Workflow listing of the reconcile.
  - Verification: `$ uv run pytest tests/roadmap/test_run_record.py`
