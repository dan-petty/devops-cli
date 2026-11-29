# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for dropped baseline file removal, default-branch preservation, plan output, and `branch-name` hook acceptance
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_rows.py tests/git/test_branch_form.py`
- [x] 1.2 Reconcile open template branches over default `base_tree` in `template_pr.py`, update `READS` and fake tree lookup, and update `.pre-commit-config.yaml`
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_rows.py tests/git/test_branch_form.py`

## 2. Documents

- [x] 2.1 Update `CONTRIBUTING.md` Naming table and OpenSpec delta specs
  - Verification: `$ uv run devops ci docs`
