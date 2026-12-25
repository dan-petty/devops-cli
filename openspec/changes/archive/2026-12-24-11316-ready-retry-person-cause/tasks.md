# Tasks

## 1. Behavior: the ready step retries only a temporary error

Kind: behavior.

- [x] 1.1 Add tests of `mark_ready` for permanent errors (a missing permission, a closed pull request, a number that holds `502`, HTTP 401 and 403) and for temporary errors (a rate limit, HTTP 429, 502, 503 and 504, the internal error of GitHub, a timeout). Give the test of the head read the errors that the client raises.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_ready.py tests/roadmap/test_watch_draft_staged_rule.py`
- [x] 1.2 Read the rate limit and the HTTP status with `src/devops_cli/github/error_classifier.py` in `src/devops_cli/roadmap/steps/ready.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_ready.py tests/roadmap/test_watch_draft_staged_rule.py`

## 2. Behavior: a finished alternatives check is no wait for a person

Kind: behavior.

- [x] 2.1 Add tests of `has_person_cause`, `due_jobs` and `is_stalled` for an item with `refine.alternatives_asked`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_phase.py`
- [x] 2.2 Read the status and `refine.next_step` with the key in `src/devops_cli/roadmap/phase.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_phase.py`

## 3. Documents

Kind: other.

- [x] 3.1 Say in `docs/ROADMAP_WORKFLOW.md` when the key counts as a wait
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
