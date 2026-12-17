# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the three scenarios
  - Verification: `$ uv run pytest tests/github/onboard/test_onboard_rows.py -k "removed_workflow or no_commit_removed"`
- [x] 1.2 Make row 10 leave out, and name, a baseline check of a removed workflow
  - Verification: `$ uv run pytest tests/github/onboard`
- [x] 1.3 Require `Semantic PR title` in `github/repository.yaml`
  - Verification: `$ uv run devops repos onboard dan-petty/devops-cli --plan --only 10`

## 2. Documents

- [x] 2.1 Describe the rule in `docs/repos/onboard.md`
  - Verification: `$ uv run devops docs check`
