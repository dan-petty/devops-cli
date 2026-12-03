# Proposal: #8163

## Why

`devops k8s probe` ended with `subprocess.TimeoutExpired` and printed no status on a route that needs 3 s or more. The `kubectl exec` call and the `curl --max-time` inside it both read `DEFAULT_PROBE_CONNECT_SECONDS`, which is 3. The timeout of the exec call fires at the same moment as curl, so curl never reports its own exit code 28.

## What Changes

- Add the constant `DEFAULT_PROBE_EXEC_MARGIN_SECONDS` to `src/devops_cli/config/defaults.py`.
- In `_request_from_pod` of `src/devops_cli/k8s/service_probe.py`, give the exec call the timeout `DEFAULT_PROBE_CONNECT_SECONDS + DEFAULT_PROBE_EXEC_MARGIN_SECONDS`. The curl bounds stay unchanged.
- Add a test that the exec call outlasts `--max-time`.
- The change carries no spec delta: no documented behavior changes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- Code: `src/devops_cli/k8s/service_probe.py`, `src/devops_cli/config/defaults.py`
- Tests: `tests/k8s/test_service_probe.py`

## Feasibility

- The premise holds: `src/devops_cli/k8s/service_probe.py` passes `str(DEFAULT_PROBE_CONNECT_SECONDS)` to `--max-time` in `_curl_command`, and passes `timeout=DEFAULT_PROBE_CONNECT_SECONDS` to `run_subprocess` in `_request_from_pod`.
- The new test failed before the fix with `assert 3 > 3.0`, and it passes after the fix.
- A route that exceeds 3 s now ends with curl exit code 28. `_request_from_pod` raises `ServiceProbeError` with that code and the stderr of curl, so the probe ends with an error that names curl exit code 28.

## Existing Tool Considered

`curl` and `kubectl exec` already bound the request. No library is needed: the fix is one constant and one argument.
