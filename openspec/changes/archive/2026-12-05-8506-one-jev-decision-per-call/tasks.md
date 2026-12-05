# Tasks

## 1. The single-request API

Kind: refactor that keeps behavior.

- [x] 1.1 Rewrite the batch tests of `test_roadmap_decision_step.py` for `decide` and `adecide`. Name `RunTimedOut` in the timeout test of `test_roadmap_decision_point.py`. Delete the class entry of the constant in `test_roadmap_limit_classes.py`. The tests fail on the base.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_decision_step.py tests/roadmap/test_roadmap_decision_point.py tests/roadmap/test_roadmap_limit_classes.py`
- [x] 1.2 Replace `decide_all` and `adecide_all` with `decide` and `adecide`, delete the gather, the semaphore, the two `except RunTimedOut` blocks and `CONST_ROADMAP_DECISION_STEP_CONCURRENCY`, and call the new functions in `ResolverChain`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_decision_step.py tests/roadmap/test_roadmap_decision_point.py tests/roadmap/test_jev_job_result.py tests/roadmap/test_roadmap_limit_classes.py`
  - Verification: `$ ! git grep -n -w -e adecide_all -e CONST_ROADMAP_DECISION_STEP_CONCURRENCY -- src tests ':!tests/fixtures'`

## 2. Documents

Kind: documents.

- [x] 2.1 Fix the docstrings that name the blocking portal or a batch, and name `decide` and `adecide` in `decision_models.md`.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Write the MODIFIED delta of the requirement "Decision requests use one event loop and a time limit".
  - Verification: `$ npm exec --offline -- openspec validate --all --strict`
