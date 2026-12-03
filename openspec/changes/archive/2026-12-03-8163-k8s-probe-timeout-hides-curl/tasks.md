# Tasks

## 1. Behavior

- [x] 1.1 In `tests/k8s/test_service_probe.py`, add a test that the timeout of the HTTP exec call is larger than the `--max-time` of its curl command
  - Verification: `$ uv run pytest tests/k8s/test_service_probe.py -k outlasts` fails before the fix
- [x] 1.2 Add `DEFAULT_PROBE_EXEC_MARGIN_SECONDS` and add it to the exec timeout in `_request_from_pod`
  - Verification: `$ uv run pytest tests/k8s/test_service_probe.py tests/commands/k8s/test_k8s_probe.py` passes
