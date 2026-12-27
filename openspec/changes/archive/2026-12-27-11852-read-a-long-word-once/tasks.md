# Tasks

## 1. A long word is read one time

Kind: behavior. Changes: `src/devops_cli/security/sanitizer.py`, `tests/security/test_private_host_masking.py`.

- [x] 1.1 Add the tests: a word of 400 KB of `a.`, `a-`, `00-`, `_`, `.` and `-.` stays as it is; a relative import stays as it is; a private host name after `-`, `--`, `.`, `_`, `é` and `a.b-` is masked with no part left. The tests of the long word and of `-`, `--`, `.` and `é` fail before the code change.
  - Verification: `$ uv run pytest -n 0 tests/security/test_private_host_masking.py`
- [x] 1.2 Give the expression for host names a left bound that is true at the start of a word only.
  - Verification: `$ uv run pytest -n 0 tests/security/test_private_host_masking.py tests/telemetry/test_telemetry_llm_content.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
