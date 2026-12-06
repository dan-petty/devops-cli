# Proposal: #8551

## Why
`src/devops_cli/github/session_transport.py` retries GET requests on `httpx2.ConnectError` and `httpx2.ConnectTimeout` (#5832), but its module docstring and ADR 0006 (`section Client`) still state that refused connects and connect timeouts are not retried.

## What Changes
- Update the `session_transport` module docstring to name `httpx2.ConnectError` and `httpx2.ConnectTimeout` as lost connections retried for GETs.
- Append a dated Status History note to ADR 0006 (`section Client`) without altering its body hash.
- Add `test_session_transport_docstring_lists_connect_retries` in `tests/github/test_github_session.py`.

## Capabilities
No spec-level behavior change (`skip_specs: true`).

## Impact
Documentation and module docstring accurately match the existing transport behavior.

## Feasibility
Confirmed against `_LOST_CONNECTION` in `src/devops_cli/github/session_transport.py:120-126` and `docs/adr/0006-github-session-requests-go-through-gidgethub.md:13`.

## Existing Tool Considered
Prose and docstring update (`alternatives` check verdict: `none`), adding no dependencies and no build cost.
