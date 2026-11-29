# Tasks

## 1. Behavior

- [x] 1.1 Update tests in `tests/commands/test_ai_ask_jev.py`, `tests/ai/mcp/test_ai_ask_jev_tool.py`, and `tests/roadmap/test_jev_job_result.py` to test required `--context`, `0.30`–`0.70` `unsure` band, UTF-8 byte budget, 10 s timeout, and multi-question `noul` batching
  - Verification: `$ uv run pytest tests/commands/test_ai_ask_jev.py tests/ai/mcp/test_ai_ask_jev_tool.py tests/roadmap/test_jev_job_result.py`
- [x] 1.2 Implement constants, timeout wiring, multi-question request/answer support, CLI/help/message updates, skill updates, and MCP tool snapshot update
  - Verification: `$ uv run pytest tests/commands/test_ai_ask_jev.py tests/ai/mcp/test_ai_ask_jev_tool.py tests/ai/mcp/test_mcp_tool_listing.py tests/roadmap/test_jev_job_result.py tests/ai/test_jev.py`

## 2. Documents

- [x] 2.1 Sync the three `ask-jev` skill copies, archive the OpenSpec change, and verify CI gates
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree`
