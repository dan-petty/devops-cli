# Proposal: Parse kubectl and mmctl JSON output in bootstrap-mattermost (#8731)

## Why

`src/devops_cli/commands/k8s/mattermost_bootstrap.py` used a custom `_extract_json_payload` helper, ignored `mmctl` exit status, continued with fallback values on empty or invalid JSON, and picked the admin user from plain-text `mmctl user list` output using a fixed bot-name list (`calls`, `github`, `system-bot`).

## What Changes

- Remove `_extract_json_payload` and parse `kubectl get pods -o json` and `mmctl --json` stdout directly with `json.loads`.
- Keep selector fallback in `_resolve_mattermost_pod` when `kubectl get pods` fails or returns empty or non-JSON output.
- Add `_run_mmctl_json` to fail fast (print error, exit 1) on nonzero exit status, empty stdout, or invalid JSON from any `mmctl` list or create call.
- Run `mmctl user list --json`, select the matching non-bot `--admin-user` or first user with `is_bot` not `True` (treating missing `is_bot` as `False`), remove the fixed bot-name list, and exit 1 when no non-bot user remains.
- Update and expand `tests/commands/test_k8s_bootstrap_mattermost.py` with recorded `mmctl` JSON shapes covering every branch.

## Existing Tool Considered

Python standard library `json.loads` covers all JSON parsing; no new dependency is added.

## Impact

- Affected files: `src/devops_cli/commands/k8s/mattermost_bootstrap.py`, `tests/commands/test_k8s_bootstrap_mattermost.py`
