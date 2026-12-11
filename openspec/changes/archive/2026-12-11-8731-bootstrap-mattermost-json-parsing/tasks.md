# Tasks: Parse kubectl and mmctl JSON output in bootstrap-mattermost (#8731)

- [x] Remove `_extract_json_payload` and parse `kubectl` and `mmctl` JSON output with `json.loads`.
- [x] Fail fast on nonzero exit status, empty output, or invalid JSON in `_run_mmctl_json`, while keeping pod selector fallback in `_resolve_mattermost_pod`.
- [x] Switch admin user lookup to `mmctl user list --json` using `is_bot` (missing treated as false), removing the fixed bot-name list.
- [x] Update and expand `tests/commands/test_k8s_bootstrap_mattermost.py` to cover every requirement and verify with `pytest`, `ruff`, `mypy`, and `devops docs check`.
