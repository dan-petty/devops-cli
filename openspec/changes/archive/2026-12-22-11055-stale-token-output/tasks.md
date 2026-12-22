# Tasks

## 1. The token build

- [x] 1.1 Add the test that runs the delete line of the target, and see it fail.
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py -k token`
- [x] 1.2 Delete the outputs in the first line of the target `design-tokens`.
  - Verification: `$ make design-tokens && git diff --exit-code -- docs/assets/css src/devops_cli/design`

## 2. Documents

- [x] 2.1 State the new behavior and the restore command in `docs/DESIGN.md`.
  - Verification: `$ uv run devops docs check`
