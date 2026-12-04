# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests: the fake GitHub stores commit parents and answers a compare; the commit parent, the files that the repository owns, the commit on the default branch alone, and a kept file
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_rows.py tests/github/onboard/test_onboard_openspec.py tests/github/onboard/test_service_onboard.py`
- [x] 1.2 Write missing files only, take the default head as parent, and read the files of the pull request with a compare (`template_pr.py`)
  - Verification: `$ uv run devops ci test tests/github/onboard/ tests/github/test_onboard_copier_update.py`

## 2. Documents

Kind: other.

- [x] 2.1 Describe the rule in `docs/repos/onboard.md` and remove the obsolete live test of the overwrite
  - Verification: `$ uv run devops ci docs`
