# Tasks

## 1. The due step of a claimed pull request with a failed check

Kind: behavior. Code.

Changes: `src/devops_cli/roadmap/steps/watch.py`, `tests/roadmap/steps/test_roadmap_due_steps.py`, `tests/roadmap/test_roadmap_watch_row.py`.

- [x] 1.1 Add the failing tests: `due_steps` gives no `fix_checks` for a draft of the bot with a failed test check whose item or pull request holds a claim, and gives `fix_checks` with no claim or with the claim of the Service; `watch_round` creates no fix-checks Job for a pull request whose item or pull request holds `owner/agent`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py`
- [x] 1.2 Add `_owner_holds` to `src/devops_cli/roadmap/steps/watch.py`, and make `_failed_steps` and `_conflict_steps` return `()` when it holds
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py`

## 2. Documents

Kind: other. Documents.

Changes: `docs/ROADMAP_WORKFLOW.md`.

- [x] 2.1 Say in `docs/ROADMAP_WORKFLOW.md` that a claimed draft gets no fix-checks Job
  - Verification: `$ uv run devops ci docs`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
