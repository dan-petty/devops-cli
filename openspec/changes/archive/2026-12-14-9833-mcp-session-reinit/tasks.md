# Tasks

- [x] 1.1 Add offline tests in `tests/roadmap/test_roadmap_mcp_session_retry.py` covering 404 session loss with warning and re-init, single retry bound, no retry on HTTP 500, and timeout covering slow second `initialize`.
- [x] 1.2 Implement `_is_session_terminated`, `_reopen_session`, and single-retry call handling in `src/devops_cli/roadmap/mcp.py` within the existing `asyncio.timeout(self._timeout_seconds)`.
- [x] 1.3 Validate OpenSpec delta `openspec/changes/9833-mcp-session-reinit/` with `openspec validate --strict` and archive before opening the pull request.
