# Tasks

## 1. Behavior

- [x] 1.1 Add failing test `test_session_transport_docstring_lists_connect_retries`
  - Verification: `$ uv run pytest -n 0 -q tests/github/test_github_session.py -k test_session_transport_docstring_lists_connect_retries`
- [x] 1.2 Update `session_transport` docstring and ADR 0006 Status History
  - Verification: `$ uv run pytest -n 0 -q tests/github/test_github_session.py tests/invariants/test_adr_records.py`
