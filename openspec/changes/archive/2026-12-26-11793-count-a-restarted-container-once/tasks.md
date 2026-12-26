# Tasks

## 1. The Service memory counts each container one time

Kind: behavior. Reads: `src/devops_cli/roadmap/project_review/sre.py`. Changes: `src/devops_cli/roadmap/project_review/catalog.yaml`, `src/devops_cli/roadmap/project_review/sre_signals.py`, `tests/roadmap/project_review/test_review_service_memory.py`.

- [x] 1.1 Add `test_a_restart_and_a_rollout_add_no_memory_to_the_service`, which runs the queries of the catalog and of the SRE section in `promtool`. On the queries before the change, it gives 0.9 and 310.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/project_review/test_review_service_memory.py`
- [x] 1.2 Change the two queries of the catalog and the two templates of `sre_signals.py`, and the definition of the memory use.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/project_review`
  - Verification: `$ ! git grep -nE 'sum ?(by ?\([^)]*\) ?)?\(max_over_time\(container_' -- src k8s`

## Workflow follow-up

- Pending an agent: after the first weekly review that runs on a release with the change, read the memory use of the Service in its report and post it in one comment on #11793. It passes when the value is below the sum of the limits.
