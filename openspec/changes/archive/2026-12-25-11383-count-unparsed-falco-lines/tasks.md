# Tasks

## 1. A line that is no alert gives no alert and is counted

Kind: behavior.

- [x] 1.1 Add failing tests to `tests/k8s/test_k8s_security_stream.py`: the Falco start line in its three forms, a cut JSON line and a line in braces that is not JSON each give no alert and a count of 1; an alert with an ISO 8601 time parses; the table output and the JSON output show the count, with and without `--severity critical`, and with and without an alert.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py`
- [x] 1.2 Return `None` for a line that is no alert, read the ISO 8601 time, add `unparsed_lines` to `SecurityStreamResult`, and print the count in `render_security_alerts`. Delete the fallback alert "Raw Syscall Alert" and its test.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py && ! git grep -n "Raw Syscall Alert" src/ tests/`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
