# Tasks

## 1. Row 6 checks the branch policy at each template ref

Kind: behavior. Reads: `src/devops_cli/github/onboard/settings_rows.py`, `tests/support/github_repository.py`. Changes: `src/devops_cli/github/onboard/settings_rows.py`, `tests/github/onboard/test_onboard_rows.py`.

- [x] 1.1 A test fails first: at a ref that renders `environments`, row 6 seals and rotates no key into an environment that another branch can deploy to, also after a write of row 5 that fails.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py -k "row_6 or release_key or plan"`
- [x] 1.2 `release_secret_row` checks each environment that gets the release key.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard tests/commands/test_repos_onboard.py`

## 2. Documents

Kind: other (documents). Changes: `docs/repos/onboard.md`.

- [x] 2.1 `docs/repos/onboard.md` gives the check of row 6 for each template ref.
  - Verification: `$ uv run devops docs check`

## Criteria

- Group 1: With a branch policy other than `main` only, row 6 is `person` and sends no secret, at a ref with and with no `environments`.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
