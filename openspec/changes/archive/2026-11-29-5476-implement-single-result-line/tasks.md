## 1. Tests First

- [x] 1.1 Add failing tests in `tests/roadmap/implement/test_roadmap_implement_submit.py` for duplicate `_report` calls, write-before-log ordering, spend-counted result-line subtraction, and zero tokens on a stopped Job without spend

## 2. Implementation

- [x] 2.1 Return early in `src/devops_cli/roadmap/implement/implement_submit.py:_report` when refreshed `item` already holds `implement.job_state`

## 3. Verification

- [x] 3.1 Verify pytest, `devops ci --check --no-cache --only lint,format,typecheck,openspec,test-tree`, archive OpenSpec, and run `fail-to-pass --base origin/main`
