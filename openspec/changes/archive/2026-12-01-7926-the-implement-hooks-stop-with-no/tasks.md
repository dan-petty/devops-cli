# Tasks

## 1. Choose the pre-commit command by the lock file

Kind: behavior.

- [x] 1.1 In `tests/roadmap/implement/test_roadmap_implement_hooks.py`, write the failing test of both commands
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_hooks.py`
- [x] 1.2 Give `pre_commit_command` the checkout, and start `uv run --frozen` only for a checkout with `uv.lock`
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_hooks.py tests/roadmap/implement/test_roadmap_implement_scoped_ci.py`

## 2. Check the image and the documents

Kind: other.

- [x] 2.1 Name `pre-commit` as a devtools tool in `RUNNER_TOOLS`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_runner_tools.py`
- [x] 2.2 Give each test repository of a locked project a `uv.lock`, and update `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops ci test tests/roadmap`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
