# Tasks

## 1. The baseline reads a template ref with no schema

Kind: behavior. Reads: `src/devops_cli/github/onboard/baseline.py`, `tests/support/github_repository.py`. Changes: `src/devops_cli/github/onboard/baseline.py`, `tests/github/onboard/test_onboard_rows.py`, `tests/support/github_repository.py`, `docs/repos/onboard.md`.

- [x] 1.1 A test fails first: with a template ref that holds no schema, the rows 2, 3, 5, 6, 9, 10 and 11 are not `not readable`.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py -k no_schema`
- [x] 1.2 `_checked_settings` validates only when the baseline holds the text of a schema, and `docs/repos/onboard.md` says so.
  - Verification: `$ uv run pytest -n 4 tests/github`
- [x] 1.3 A test fails first: with no schema, a settings file of a wrong shape makes row 10 `not readable`.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py -k wrong_shape`
- [x] 1.4 A test fails first: with a rendered file with no `environments`, row 6 seals the release key or gives the OpenTofu step.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py -k "row_6 or rows_5_and_6"`
- [x] 1.5 A test fails first: row 6 seals no key into an environment `release` that another branch can deploy to, and the dry run lists its two reads.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard -k "other_branches_reach or reads_of_the_environment"`

## 2. The checks of the repository

Kind: other (checks). Changes: no file.

- [x] 2.1 The specifications pass.
  - Verification: `$ openspec validate --all --strict`
- [x] 2.2 The full gate of the repository passes.
  - Verification: `$ make lint`

## Criteria

- Group 1: A test proves that a template ref with no schema leaves the baseline rows readable, and the tests of a file that the schema refuses still pass.
- Workflow follow-up: After the release is live, a run of the onboard job writes the onboarding item #10257 again with no `not readable` row for the schema.
