# Tasks

## 1. Behavior

- [x] 1.1 Make the archive double idempotent by removing an existing archive destination before `shutil.move`, and add a regression test calling it twice.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/roadmap/steps/test_roadmap_step_fix_conflict.py -n auto -q`

## 2. Documents

- [x] 2.1 Verify static checks and test-tree invariants.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,test-tree`
