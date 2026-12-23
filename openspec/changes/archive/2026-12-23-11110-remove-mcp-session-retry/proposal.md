# Proposal: #11110

## Why
The session retry helpers (`_is_session_terminated`, `_reopen_session`, `_call_with_session_retry`) in `src/devops_cli/roadmap/mcp.py` never run. The sole caller uses `direct_call_tool` against a stateless MCP server, so `call_tool` is bypassed.

## What Changes
Remove `_is_session_terminated`, `_reopen_session`, `_call_with_session_retry`, and the unused `logging` import and `logger` from `src/devops_cli/roadmap/mcp.py`. Remove `tests/roadmap/test_roadmap_mcp_session_retry.py` and the lost-session requirement from `openspec/specs/roadmap-mcp-client/spec.md`.

## Capabilities
- `roadmap-mcp-client`: remove unused session reinitialization requirement.

## Impact
No runtime change for stateless MCP calls. Reduces `mcp.py` and test suite size by 284 net lines.

## Feasibility
Confirmed via `git grep` on `src/`, `tests/`, `k8s/`, and `docs/`. `roadmap.stage.mcp` has no remaining references in `k8s/README.md`.

## Existing Tool Considered
Not applicable; this change deletes unused code.
