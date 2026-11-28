# Design

## Decisions
- **Publish from `_close_session` when `in_runner=True` after `ReviewSession.publish()`**: Publishing after local rename keeps staging intact on errors and leaves the readable local session directory intact when S3 uploads fail after bounded retries.
- **Dedicated `cache` session target (`sessions/<owner>/<repo>/<session-id>/`) in `devops_cli.store`**: `CONTENT_KINDS["review-session"]` remains `reports-private` for `#4761` CLI subcommands (`devops store publish/doctor`), while the runner session publisher reads the store adapter's `cache` target (`session_store_target()`), rejects any bucket other than `"cache"` (including `"reports"` and `"reports-private"`) with `StoreError` before any upload, and writes no bucket lifecycle rules.
- **Local-first fallback inside `devops review findings` only**: `_find_session_dir` remains local-only so `devops review verify` continues to require a local session directory and exits 1 with `session_not_found` when only a stored session exists. When `_find_session_dir` returns `None`, `devops review findings` resolves the checkout's `RepoRef.path_parts` and fetches `findings.json` or `candidates.json` from `cache` without creating a local session folder; MCP `review_findings` shares the exact CLI path.
- **Declare `request-plan` and `--dry-run` on `devops review findings`**: Because `devops review findings` now issues an S3 GET when no local session exists, it moves from `no-external-request` to `request-plan` and prints the planned `S3 GET` for `sessions/<owner>/<repo>/<session-id>/` under `--dry-run` when local is absent (while still printing local findings cleanly when local is present).

## Rejected alternatives
- **Use a pod disk volume without object store upload**: Rejected because runner pods stop after execution and lose local session folders.
- **Store fallback inside `_find_session_dir`**: Rejected because `devops review verify` and other local writers use `_find_session_dir` and cannot write verdicts back to remote S3 objects.
- **Allow callers to pass a bucket name to the session publisher**: Rejected because callers could accidentally target anonymously readable `reports` or `reports-private` buckets; taking the `cache` target from the adapter and refusing any non-`cache` bucket prevents accidental public exposure of cited code.
