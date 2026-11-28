# Proposal: #4768

## Why
When `devops review` runs in a runner pod, the published session folder (`review.md`, `findings.json`, `findings.sarif`, `files/`) stays on the pod disk. The pod stops and removes that local folder, so `devops review findings`, the MCP `review_findings` tool, and callers reading session evidence cannot read it from another pod.

## What Changes
- Add a private `cache` store target (`sessions/<owner>/<repo>/<session-id>/`) in `devops_cli.store` and a session store publisher/reader that upload every file of a published session relative to the session directory and refuse any bucket other than `cache` before any upload, with no lifecycle configuration writes.
- When a review runs with `in_runner=True` and reports a session, upload the published session files through the store adapter after `ReviewSession.publish()`, retrying transient failures and exiting nonzero while keeping the local session folder if storage still fails.
- Update `devops review findings` (and the MCP `review_findings` tool that invokes it) to read the local session folder first, fall back to the store under `sessions/<owner>/<repo>/<session-id>/` from the checkout origin when no local folder exists, declare `request-plan` with `--dry-run`, and report both the local reviews directory and the store prefix when neither holds the session, while keeping `devops review verify` local-only.

## Capabilities
- `review-session`: Add store publication on runner completion and local-first store fallback for `devops review findings` / MCP `review_findings`, preserving local-only `devops review verify`.

## Impact
- `src/devops_cli/store/`: session `cache` target, bucket safety guard, recursive session publish and session JSON fetch helpers with retries.
- `src/devops_cli/ai/review/runner.py`, `src/devops_cli/commands/review.py`, `src/devops_cli/review/review_plans.py`, `src/devops_cli/lang/en/messages.py`: runner session upload, `findings` local-first store fallback and `--dry-run` `request-plan`, and generated docs / MCP tool snapshot.

## Feasibility
Confirmed against source: `ReviewSession.publish()` in `src/devops_cli/review/session.py:170` returns the published folder; `_close_session()` in `src/devops_cli/ai/review/runner.py:1066` is the single publish hook for reported sessions; `list_findings()` in `src/devops_cli/commands/review.py:1079` and `_require_session_dir()` at line `1162` separate `findings` from `verify`; `RepoRef.path_parts` in `src/devops_cli/github/repo_ref.py:150` supplies the casefolded owner and name; and `StoreClient` / `InMemoryStoreClient` in `src/devops_cli/store/client.py` and `tests/support/fakes/store.py` provide the object store boundary. The `cache` 7-day lifecycle policy lives in `dan-petty/homelab` (`k8s/object-store/buckets.yaml`).

## Existing Tool Considered
`boto3` (`https://pypi.org/project/boto3`), Apache-2.0, already pinned in `pyproject.toml` and `uv.lock` and wrapped by `BotoStoreClient` (#4761). No new dependency is needed.
