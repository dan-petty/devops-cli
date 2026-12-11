# Design: Parse kubectl and mmctl JSON output in bootstrap-mattermost (#8731)

## Decisions

- **Standard library parsing**: Remove `_extract_json_payload` and call `json.loads` directly on stripped stdout. Verified on live cluster `mmctl --local user list --json` that human-readable count text goes to stderr while stdout is pure JSON, bot users carry `"is_bot": true`, and human accounts omit `is_bot`.
- **Fail fast on `mmctl`**: `_run_mmctl_json` checks `returncode != 0`, empty stdout, and `json.JSONDecodeError`, printing a clear error and raising `typer.Exit(1)` instead of falling back to empty lists or team names.
- **Pod selector fallback**: `_resolve_mattermost_pod` continues to the next label selector when a `kubectl get pods` call exits nonzero or returns empty/non-JSON output.
- **User selection**: `_find_admin_user_id` filters out only entries with `is_bot is True`, checks `--admin-user` against non-bot `id` and `username`, falls back to the first non-bot user, and exits 1 if none remain.
