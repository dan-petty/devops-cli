# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests for rows 9 to 11, the Service round and the entries of the setting
  - Verification: `$ uv run pytest -n 4 tests/github/onboard`
- [x] 1.2 Add `github.leaf_repositories`, skip rows 9 and 11 and leave out the template checks in row 10
  - Verification: `$ uv run pytest -n 4 tests/github/onboard tests/commands/test_config_cmd.py tests/security/test_config_declarations.py`

## 2. Documents

- [x] 2.1 Name the setting in `docs/repos/onboard.md` and generate the configuration documents
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: set `github.leaf_repositories` to `dan-petty/devtools` in the ConfigMap `devops-cli-config-overrides` of the deployed Service, close the open template pull request of that repository, and post the result of the next onboarding round.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
