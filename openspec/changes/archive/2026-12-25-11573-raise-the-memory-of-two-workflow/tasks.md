# Tasks

## 1. The two steps hold the size of the rule

Kind: manifest. Changes: `k8s/devops/workflowtemplate-project-review.yaml`, `k8s/devops/workflowtemplate-roadmap-metrics.yaml`, `tests/k8s/test_workflow_step_memory.py`.

- [x] 1.1 Write `test_the_step_requests_and_limits_the_memory_of_the_rule`, which computes the size from the 7-day maximum.
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_workflow_step_memory.py` (fails on the base)
- [x] 1.2 Set 1193Mi for `due-review` and 1150Mi for `metrics`, as request and as limit.
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_workflow_step_memory.py`
