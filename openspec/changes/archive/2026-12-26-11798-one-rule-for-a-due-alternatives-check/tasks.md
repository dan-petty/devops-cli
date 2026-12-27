# Tasks

## 1. One rule for a due check (behavior)

- [x] 1.1 Write `test_the_round_and_the_due_jobs_give_one_answer` and `test_explain_names_an_alternatives_check_that_is_due`, and see them fail
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_roadmap_alternatives_due.py tests/roadmap/test_roadmap_explain.py`
- [x] 1.2 Move the rule to `alternatives_due.py`, and call it from the round and from `due_jobs`
  - Verification: `$ uv run pytest -q -n 2 tests/roadmap/test_roadmap_alternatives_due.py tests/roadmap/test_due_jobs.py tests/roadmap/test_roadmap_alternatives_recheck.py`
- [x] 1.3 Read the ADRs from the clone in `explain_item`, and state the rule in `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run pytest -q -n 2 tests/roadmap/test_roadmap_explain.py tests/invariants/test_roadmap_workflow_doc.py`
