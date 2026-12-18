# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests for 11 minutes unschedulable and 5 or 9 minutes Pending
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_deadline.py -k "unschedulable or placed"`
- [x] 1.2 Read the condition in `job_pods` and end the Workflow in `manage_deadlines`
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_deadline.py tests/k8s`

## 2. Documents

- [x] 2.1 Spec delta of `roadmap-implement-job/deadline`
  - Verification: `$ uv run devops openspec validate 10615-unschedulable-lane-slot`
