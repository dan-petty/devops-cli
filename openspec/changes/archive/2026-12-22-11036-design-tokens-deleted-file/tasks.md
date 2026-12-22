# Tasks

## 1. The check of the token outputs

- [x] 1.1 Add the test that runs the script of the step, and see the two cases with a removed file fail.
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py -k token_output`
- [x] 1.2 Add `--ignore-removal` to the `git add` of the step.
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py`

## 2. Documents

- [x] 2.1 Name the differences that fail the job, and the limit, in `docs/DESIGN.md` and `docs/SDLC.md`.
  - Verification: `$ uv run devops docs check`
