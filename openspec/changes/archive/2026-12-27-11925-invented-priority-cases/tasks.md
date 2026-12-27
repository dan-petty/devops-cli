# Tasks

## 1. The cases

Kind: data. Changes: `src/devops_cli/roadmap/intake_priority_cases.json`, `tests/roadmap/test_roadmap_priority_eval.py`.

- [x] 1.1 Change the test of the fixture first, and see it fail. It expects 13 cases of `dan-petty/devops-cli`, 4 cases of `example/platform`, and an `about` text that says which cases are invented.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_priority_eval.py`
- [x] 1.2 Write the 4 invented cases and the `about` text.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_roadmap_priority_eval.py tests/commands/test_roadmap_eval_intake.py`
  - Verification: `$ uv run devops roadmap eval intake --priority --dry-run`

## 2. The documents

Kind: documents. Changes: `docs/roadmap/intake.md`, the docstring of `src/devops_cli/roadmap/priority_eval.py`, a comment in `tests/invariants/test_no_review_scan_job.py`.

- [x] 2.1 Say in each place which cases are invented, and name the rule of each one on the page.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: run `uv run devops roadmap eval intake --priority` with the intake model, and post the result in one comment on #11925. The bar is 13 of 17 matches, and `P0-Critical` for #9468, #9478 and #9502.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
