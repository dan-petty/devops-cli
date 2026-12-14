# Proposal

## Why

The MCP server of devops-cli gives chat clients cut tables and invalid JSON (#9766). A child `devops` process has no TTY, so Rich draws each table 80 columns wide and cuts the column heads. The output bound cuts text at 4000 characters in the middle of a record. Hand-written tools skip the secret mask and the bound. A chat client then reads `Na… St… R… A…` and cannot parse the JSON of `prometheus_query` or `brain_search`.

## What Changes

- The dispatcher sets `COLUMNS=160` in the environment of the child `devops` process and removes trailing spaces from each output line.
- The output bound parses JSON before it cuts. A JSON list over 4000 characters becomes an object with a `records` list and a `_meta.dropped` count. A JSON object over the bound drops records from its longest list-valued field, sets `_meta.dropped`, and keeps its other fields. Other text, and JSON that dropping records cannot bring to 4000 characters or less, ends at a complete line.
- One finalizer masks secrets and then bounds the text. Generated tools and the four hand-written tools that return text use it: `security_intel_package`, `security_intel_network`, `scan_uv_audit` and `k8s_tempo_info`.
- Tests in `tests/ai/mcp/test_mcp_dispatcher.py` and `tests/ai/mcp/test_mcp_output_bounds.py` prove the table width, the JSON bound, the line bound and the hand-written mask.

The change fits one pull request.

## Capabilities

### New Capabilities

- `mcp-tool-output`: how an MCP tool masks and bounds the text that it returns, with record-bound JSON and line-bound text.

### Modified Capabilities

- `mcp-dispatch`: the child process gets `COLUMNS=160`, and the dispatcher removes trailing spaces from each output line.

## Impact

- `src/devops_cli/ai/mcp/dispatcher.py`: set the child `COLUMNS` and remove trailing spaces of each line.
- `src/devops_cli/ai/mcp/server.py`: record-bound JSON, line-bound text, and the shared finalizer.
- `src/devops_cli/config/constants.py`: the child column count.
- `tests/ai/mcp/test_mcp_dispatcher.py`, `tests/ai/mcp/test_dispatcher_contract.py` and `tests/ai/mcp/test_mcp_output_bounds.py`: the new and changed tests.
- No dependency, API, manifest or configuration change.

## Feasibility

The premise holds in the current tree and in the probe of the issue.

- `_bound_output` (`src/devops_cli/ai/mcp/server.py:64-68`) cuts `text[:max_chars]`. A local probe passed a JSON list of 8170 characters. The bound returned 4037 characters, and `json.loads` raised `JSONDecodeError` at char 4001.
- The dispatcher (`src/devops_cli/ai/mcp/dispatcher.py:194`) sets no `COLUMNS`. The issue probe of `devops k8s pods --namespace devops | cat` gives `Na…`, and `COLUMNS=160` gives `Namespace … Status Ready`.
- Generated tools call `_run_mcp_cmd` (`src/devops_cli/ai/mcp/generator.py:826`), which masks and bounds. The hand-written tools return their result directly (`src/devops_cli/ai/mcp/server.py:99-140`).

## Existing Tool Considered

FastMCP is in use. `ResponseLimitingMiddleware` (FastMCP 4.2.5, `fastmcp/server/middleware/response_limiting.py:75-101`) cuts the text at a UTF-8 byte boundary (`encoded[:target_size]`), so JSON stays invalid. It gives no count of dropped records, no secret mask and no `COLUMNS` for the child process. The change keeps FastMCP and adds only the parts that the middleware lacks. The written cost of the helper is about 2,000 tokens to build, 100 tokens per month to keep, and 4 hours to fix until it matches the tool. The elapsed time is about 4 hours. No library covers the record-aware JSON bound, the dropped count, the line bound, the mask of hand-written tools and the child `COLUMNS`.

Deleted internal code: none. The change replaces the character cut in `_bound_output` and the inline mask call in `_run_mcp_cmd` (`src/devops_cli/ai/mcp/server.py:81`) with the shared finalizer.
