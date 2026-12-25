# Tasks

## 1. Hook

- [x] 1.1 Refuse the push when the `git log` of the messages, of the names or of the merge resolutions ends early. Let a push of a tag, of a merge and of a branch pass, and give each text to the scan.
  - Verification: `$ uv run pytest -q -n 0 tests/git/test_gitleaks_domain_hook.py`
- [x] 1.2 Keep the total of the push limits below the limit of the agent shell.
  - Verification: `$ uv run pytest -q -n 0 tests/invariants/test_workflow_contracts.py -k pre_push`
