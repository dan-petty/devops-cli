# Tasks

## 1. Mask the value after two names

Kind: behavior. Changes: `src/devops_cli/security/sanitizer.py`, `tests/security/test_secret_redaction.py`.

- [x] 1.1 Write the failing tests for lines with two names in plain text and in one to three JSON strings, and for tokens that end in a credential word
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py -k "two_credential_names or ends_in_a_credential_word"`
- [x] 1.2 Keep the credential word of a second name in the rules for a word with a space
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py`

## Workflow follow-up

- Pending an agent: after the merge, run the script of #11894 on `main` and post in one comment that it prints `False` three times.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
