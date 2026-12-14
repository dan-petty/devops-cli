# Tasks

## 1. Behavior

- [x] 1.1 Write the role tests: a planning call of `pr_view` and of `grafana_search` returns the answer of its command. See them fail.
  - Verification: `$ uv run pytest -q tests/ai/mcp/test_mcp_roles.py -k chat_read`
- [x] 1.2 Add the 2 rows to `CONST_MCP_EXPOSURE_TABLE` and the 2 entries to `TOOLS`. Update the tool counts and the tool listing snapshot.
  - Verification: `$ uv run pytest -q tests/ai/mcp tests/roadmap/test_roadmap_tools.py`

## 2. Documents

- [x] 2.1 Generate docs/MCP_TOOLS.md again.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- #9957: a tool that gives a chat client the alerts that fire.
- #9903: the `devops k8s events` command and its planning tool.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
