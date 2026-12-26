# Tasks

## 1. A JSON object is an alert only with the three fields

Kind: behavior. Reads: `src/devops_cli/k8s/security_stream.py`, `src/devops_cli/models/k8s.py`. Changes: `src/devops_cli/k8s/security_stream.py`, `tests/k8s/test_k8s_security_stream.py`.

- [x] 1.1 Add tests to `tests/k8s/test_k8s_security_stream.py`: `test_parse_falco_alert_json_without_a_field_is_no_alert` for a JSON object without `rule`, one without `priority` and one without `output`; `test_parse_falco_alert_json_with_a_value_of_another_type_is_no_alert` for a `rule` that is an object and a `rule` that is null; `test_a_non_alert_json_line_is_counted_as_unread` for one valid Falco JSON alert line and one JSON object with no `rule` in the stream, which gives 1 alert and an `unparsed_lines` of 1. All three fail before the code change.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py`
- [x] 1.2 In `_parse_json_falco_alert` of `src/devops_cli/k8s/security_stream.py`, return `None` when the decoded object holds no `rule`, no `priority` or no `output`, and pass the values of `time`, `rule`, `priority`, `source`, `output`, `output_fields` and `tags` to `FalcoAlert` with no `str(...)` coercion. Type the return as `FalcoAlert | None` and state the condition in the docstring. Keep `parse_falco_alert` the only caller; its `except ValueError, RecursionError` turns a `ValidationError` into `None`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py`
  - Verification: `$ ! git grep -n 'Custom Security Rule' src/devops_cli/k8s/security_stream.py`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run python -c "from devops_cli.k8s.security_stream import parse_falco_alert; print(parse_falco_alert('{\"level\":\"info\",\"msg\":\"config loaded\"}'))"` on the default branch and post the result (expected `None`) in one comment on #11820.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
