# Tasks

## 1. Filter closed devops-study items out of owner decisions (behavior)

- [ ] 1.1 In `tests/roadmap/project_review/test_review_budget.py`, add `test_owner_decisions_exclude_closed_devops_study_items` with a `ListingSnapshot` containing an open issue, a closed issue, and an open pull request each holding a valid `devops-study` comment, and assert that `evaluate_self_improvement(...).owner_decisions` contains only the open issue's `devops-study` row. Watch the test fail before changing production code.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_budget.py -k test_owner_decisions_exclude_closed_devops_study_items`
- [ ] 1.2 In `src/devops_cli/roadmap/project_review/self_improvement.py`, extract `_collect_open_study_decisions(snapshot)` filtering `study_lines(snapshot)` to open non-pull-request issues (`not issue.pull_request and issue.state == "open"`) and call it from `_collect_owner_decisions`. Verify tests, fail-to-pass, Ruff, mypy, and complexity caps.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_budget.py tests/roadmap/project_review/test_review_readers.py`
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`

## 2. Spec validation and checks (other)

- [ ] 2.1 Validate OpenSpec artifacts, documentation checks, and lint gates.
  - Verification: `$ uv run devops openspec validate --all --strict`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 10124-exclude-closed-devops-study-items-from`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
