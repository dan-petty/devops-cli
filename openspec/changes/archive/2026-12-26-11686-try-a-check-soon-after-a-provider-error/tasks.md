# Tasks

## 1. The delay (behavior)

- [x] 1.1 Write `tests/roadmap/test_roadmap_alternatives_infra_retry.py`, and see it fail on the base
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_roadmap_alternatives_infra_retry.py`
- [x] 1.2 Add `src/devops_cli/roadmap/alternatives_retry.py`, use it in the selection and the wake, and record the class and the count in both writers
  - Verification: `$ uv run pytest -q -n 3 tests/roadmap/test_roadmap_alternatives_infra_retry.py tests/roadmap/test_roadmap_alternatives.py tests/roadmap/test_roadmap_alternatives_publish.py tests/roadmap/test_roadmap_urgent_wake.py tests/roadmap/test_roadmap_limit_classes.py`

## 2. The report (behavior)

- [x] 2.1 Write the failing test in `tests/roadmap/test_roadmap_explain.py`, then leave the job out of `due_jobs` in the delay and print the time of the next try
  - Verification: `$ uv run pytest -q -n 3 tests/roadmap/test_roadmap_explain.py tests/roadmap/test_due_jobs.py`

## 3. The documents (documents)

- [x] 3.1 State the two delays in `docs/roadmap/alternatives.md`, name the keys in `docs/ROADMAP_WORKFLOW.md`, and generate the documents
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release runs in the cluster and a check fails with `infra=true` (Loki, `roadmap job result: job=alternatives`), post in one comment on #11686 the time of the next check of that item. Limit: 7 days.
