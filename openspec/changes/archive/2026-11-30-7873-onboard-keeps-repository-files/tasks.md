# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests for the owned files, the template repository, the Service write pass and the render with the program `copier`
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_rows.py tests/github/onboard/test_service_onboard.py tests/github/test_onboard_copier_update.py`
- [x] 1.2 Find the owned files with a second render (`baseline.py`) and keep the held ones in row 9 (`template_pr.py`)
  - Verification: `$ uv run devops ci test tests/github/onboard/ tests/github/test_onboard_copier_update.py`
- [x] 1.3 Skip rows 9 and 11 of the template repository (`run.py`, `client.py`) and list its read in the dry run (`routes.py`)
  - Verification: `$ uv run devops ci test tests/github/onboard/ tests/commands/test_repos_onboard.py`
- [x] 1.4 Repair the template branch with no empty tree, restore a deleted owned file, hold an owned path that reads as no text, and check both names of the repository
  - Verification: `$ uv run devops ci test tests/github/onboard/ tests/github/test_onboard_copier_update.py tests/commands/test_repos_onboard.py`

## 2. Documents

Kind: other.

- [x] 2.1 Describe both rules in `docs/repos/onboard.md`
  - Verification: `$ uv run devops ci docs`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
