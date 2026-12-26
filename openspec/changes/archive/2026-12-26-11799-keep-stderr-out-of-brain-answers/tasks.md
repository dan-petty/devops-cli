# Tasks

## 1. The answer

Kind: behavior. Changes: `src/devops_cli/ai/mcp/dispatcher.py`, `src/devops_cli/ai/mcp/brain_endpoint.py`, `src/devops_cli/roadmap/brain_client.py`, `tests/ai/mcp/`, `tests/commands/test_brain_endpoint_writes.py`.

- [x] 1.1 Write the tests, and see them fail
  - Verification: `$ uv run pytest -q -n 0 tests/ai/mcp/test_mcp_http.py tests/commands/test_brain_endpoint_writes.py`
- [x] 1.2 Run the child with `-W ignore`, and take the stdout alone for a brain command that succeeds
  - Verification: `$ uv run pytest -q -n 2 tests/ai/mcp tests/roadmap/test_brain_client.py tests/commands/test_brain_endpoint_commands.py`

## Workflow follow-up

- Pending an agent, after the release: `devops brain list`, `search` and `digest` answer through a port-forward to `brain-mcp`, one answer is longer than 4,000 characters, and the result is on #11799 and #9694. No person sets `roadmap.brain.url` before that.
