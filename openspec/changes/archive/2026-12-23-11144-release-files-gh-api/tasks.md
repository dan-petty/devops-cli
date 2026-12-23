# Tasks

## 1. Check the files with no request

- [x] 1.1 Write the tests of the command and see them fail, then read the files from `--files`
  - Verification: `$ uv run pytest tests/release/test_release_files.py -q`
- [x] 1.2 Write the test of the step and see it fail, then read the compare with `gh api`
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py -q`

## 2. Documents

- [x] 2.1 Describe the new input in `RELEASE_CYCLE.md`
  - Verification: `$ uv run devops docs check`
