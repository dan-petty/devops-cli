# Proposal

## Why

The MCP server of devops-cli gives chat clients cut tables and invalid JSON (#9766). A child `devops` process has no TTY, so Rich draws each table 80 columns wide and cuts the column heads. The output bound cuts text at 4000 characters in the middle of a record. Hand-written tools skip the secret mask and the bound. A chat client then reads `Na… St… R… A…` and cannot parse the JSON of `prometheus_query` or `brain_search`.

## What Changes

- The dispatcher sets `COLUMNS=160` in the environment of the child `devops` process and removes trailing spaces from each output line. A generated tool table of 120 columns keeps its column heads whole.
- The output bound parses JSON before it cuts. A JSON list over 4000 characters becomes an object with a `records` list and a `_meta.dropped` count. A JSON object over the bound drops records from its longest list-valued field and keeps its other fields, other lists included. Text over the bound ends at a complete line. JSON that dropping records cannot bring to 4000 characters or less (a scalar, an object with no list field, or an object whose other fields or other lists are too large) takes the line bound and is no longer valid JSON.
- One finalizer masks secrets and then bounds the text. Generated tools and the four hand-written tools that return text use it: `security_intel_package`, `security_intel_network`, `scan_uv_audit` and `k8s_tempo_info`. Each resource whose body is a `devops` command already calls `_run_mcp_cmd`, so it gets the same finalizer: a resource that returns JSON over the bound gets the record rewrite, and its subscribers get the rewritten text. The resources `resource://libraries/indexed` and `resource://mcp/tools` build their text in the server process, and the change leaves them as they are. `hydrate_tool_domain` returns a structured object and keeps its return type.
- Tests in `tests/ai/mcp/test_mcp_dispatcher.py` and `tests/ai/mcp/test_mcp_output_bounds.py` prove the table width, the JSON record bound, the line bound, the hand-written mask and a resource.

The change fits one pull request.

## Capabilities

### New Capabilities

- `mcp-tool-output`: how an MCP tool or resource masks and bounds the text that it returns, with record-bound JSON and line-bound text.

### Modified Capabilities

- `mcp-dispatch`: the child process gets `COLUMNS=160`, and the dispatcher removes trailing spaces from each output line.

## Impact

- `src/devops_cli/ai/mcp/dispatcher.py`: set the child `COLUMNS` and remove trailing spaces of each line.
- `src/devops_cli/ai/mcp/server.py`: record-bound JSON, line-bound text, and the shared finalizer. The resources that call `_run_mcp_cmd` (`src/devops_cli/ai/mcp/server.py:146-155`, `159-333`) get it with no edit.
- `src/devops_cli/config/constants.py`: the child column count.
- `tests/ai/mcp/test_mcp_dispatcher.py` and `tests/ai/mcp/test_mcp_output_bounds.py`: the new tests.
- No dependency, API, manifest or configuration change.

## Feasibility

The premise holds in the current tree and in the probe of the issue.

- `_bound_output` (`src/devops_cli/ai/mcp/server.py:64-68`) cuts `text[:max_chars]`. A local probe with Python 3.15.3 and devops-cli 0.342.5 passed a JSON list of 8170 characters. The bound returned 4037 characters, and `json.loads` raised `JSONDecodeError: Expecting ',' delimiter: line 2 column 1 (char 4001)`.
- The dispatcher (`src/devops_cli/ai/mcp/dispatcher.py:194`) passes `{**(env or {}), CONST_MCP_CALL_ENV: "1"}` to `run_subprocess` and sets no `COLUMNS`. A local probe with Rich 15.0.0 drew a 121-column table as `Namespacexxxxxxxx…` and `Statusyyyy…` with no `COLUMNS`, and with `COLUMNS=160` it drew the whole column names. The issue probe of `devops k8s pods --namespace devops | cat` on v0.342.1 gives `Na…`, and `COLUMNS=160` gives `Namespace … Status Ready`.
- Generated tools call `_run_mcp_cmd` (`src/devops_cli/ai/mcp/generator.py:826`), which masks and bounds. The hand-written tools return their result directly (`src/devops_cli/ai/mcp/server.py:99-140`).
- The registry test names 5 hand-written tools (`tests/ai/mcp/test_mcp_tool_registry.py:28-34`). Four return text (`src/devops_cli/ai/mcp/server.py:99-140`). `hydrate_tool_domain` returns a dictionary (`src/devops_cli/ai/mcp/server.py:515-543`).

## Existing Tool Considered

FastMCP is in use. `ResponseLimitingMiddleware` (FastMCP 4.2.5, `fastmcp/server/middleware/response_limiting.py:75-101`) bounds each tool response, hand-written tools included, and it can limit a list of tool names. It cuts the text at a UTF-8 byte boundary (`encoded[:target_size]`), so JSON stays invalid. It gives no count of dropped records, no secret mask and no `COLUMNS` for the child process. The change keeps FastMCP and adds only the parts that the middleware lacks. The written cost of the helper is about 2,000 tokens to build, 100 tokens per month to keep, and 4 hours to fix until it matches the tool. The elapsed time is about 4 hours. No library covers the record-aware JSON bound, the dropped count, the line bound, the mask of hand-written tools and the child `COLUMNS`.

Deleted internal code: none. The change replaces the character cut in `_bound_output` (`src/devops_cli/ai/mcp/server.py:64-68`) and the inline mask call in `_run_mcp_cmd` (`src/devops_cli/ai/mcp/server.py:81`) with the shared finalizer.
