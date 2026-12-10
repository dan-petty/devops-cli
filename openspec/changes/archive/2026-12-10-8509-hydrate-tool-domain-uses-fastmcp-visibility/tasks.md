# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/ai/mcp/test_mcp_domain_hydration.py` for the notification, the second session and the call before a hydration.
  Verification: `$ uv run pytest -q -n0 tests/ai/mcp/test_mcp_domain_hydration.py`
- [x] 1.2 Tag each lazy tool with its domain, disable the tags, and make `hydrate_tool_domain` enable them for the session. Remove the gate and the process-wide set.
  Verification: `$ uv run pytest -q -n0 tests/ai/mcp/test_mcp_domain_hydration.py tests/ai/mcp/test_mcp_tool_listing.py`
- [x] 1.3 Move the tests that read or call a lazy tool to `registered_tool` and to the session helpers of `tests/support/mcp_client.py`.
  Verification: `$ uv run pytest -q tests/ai/mcp tests/ai/tools tests/roadmap/intake`

## 2. Documents

- [x] 2.1 Correct the texts that name the gate, and regenerate the documents.
  Verification: `$ uv run devops docs check`
