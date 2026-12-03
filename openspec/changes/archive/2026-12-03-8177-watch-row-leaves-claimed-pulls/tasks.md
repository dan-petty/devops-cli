# Tasks

## 1. The due step of a claimed pull request with a failed check

Kind: behavior. Code.

Changes: `src/devops_cli/roadmap/steps/watch.py`, `tests/roadmap/steps/test_roadmap_due_steps.py`, `tests/roadmap/test_roadmap_watch_row.py`.

- [x] 1.1 Add the failing tests: `due_steps` gives no `fix_checks` for a bot pull request, a draft or a ready one, with a failed test check whose item or pull request holds a claim, and gives `fix_checks` with no claim or with the claim of the Service; `watch_round` creates no fix-checks Job for a pull request whose item or pull request holds the owner label of an agent or a person, and creates one when the item holds `owner/service`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py`
- [x] 1.2 Add `_owner_holds` to `src/devops_cli/roadmap/steps/watch.py`, and make `_failed_steps` and `_conflict_steps` return `()` when it holds
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py`

## 2. Documents

Kind: other. Documents.

Changes: `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`.

- [x] 2.1 Say in `docs/ROADMAP_WORKFLOW.md` and `docs/CLUSTER.md` that a claimed bot pull request gets no fix-checks Job
  - Verification: `$ uv run devops ci docs`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
