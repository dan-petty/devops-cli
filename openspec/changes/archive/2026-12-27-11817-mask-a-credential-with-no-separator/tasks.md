# Tasks

## 1. Mask the credential on the next line

Kind: behavior. Changes: `src/devops_cli/security/sanitizer.py`, `tests/security/test_secret_redaction.py`.

- [x] 1.1 Write the failing tests: nine names with a space, after five lines with a credential or a reference, in zero to three JSON strings; a word that is no name; and two names on one line
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py -k "no_separator or no_name or two_names"`
- [x] 1.2 Extend `_NEXT_LINE`
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py`

## Workflow follow-up

- Pending an agent: after the merge, run the script of #11817 on `main` and post in one comment that it prints `False False` two times.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
