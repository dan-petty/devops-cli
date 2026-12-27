# Tasks

## 1. The fact counts a pod under gVisor

Kind: behavior. Reads: `src/devops_cli/roadmap/project_review/dispatch.py`. Changes: `src/devops_cli/roadmap/project_review/catalog.yaml`, `src/devops_cli/roadmap/project_review/page.py`, `src/devops_cli/roadmap/project_review/summaries.py`, `tests/roadmap/project_review/test_review_cpu_throttling.py`.

- [x] 1.1 Add the tests, which run the query and the base of the shipped fact in `promtool`. On the query before the change, a pod with periods on the pod series only has no row.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/project_review/test_review_cpu_throttling.py`
- [x] 1.2 Add the second part of the query, and change the definition.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/project_review/test_review_cpu_throttling.py`
- [x] 1.3 Name the row by its `workload` on the page, and say "containers or pods" in the two summary texts.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/project_review`

## Workflow follow-up

- Pending an agent: after the first review that runs on a release with the change and with the agent pods under gVisor (#11325), read the rows of `prometheus.cpu_throttling` in its `data.json` and post them in one comment on #11819. It passes when a row has the label `workload` with the component of an agent pod, or when the same query with no limit gives such a row below 0.25.
