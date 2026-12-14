# Design

## Context

See proposal.md for the problem.

- `CONST_MCP_MAX_COMMAND_OUTPUT_CHARS` is 4000 (`src/devops_cli/config/constants.py:577`).
- `DEFAULT_TRUNCATION_SUFFIX` is `\n...[truncated due to context budget]` (`src/devops_cli/config/defaults.py:474`).
- `_bound_output` (`src/devops_cli/ai/mcp/server.py:64-68`) cuts at a character index.
- `_run_mcp_cmd` (`src/devops_cli/ai/mcp/server.py:71-84`) masks the child output and calls `_bound_output`. Generated tools use it (`src/devops_cli/ai/mcp/generator.py:826`).
- The hand-written text tools (`src/devops_cli/ai/mcp/server.py:99-140`) return raw text.
- The dispatcher sets only `DEVOPS_CLI_MCP_CALL` (`src/devops_cli/ai/mcp/dispatcher.py:194`). `_combine_output_parts` (`src/devops_cli/ai/mcp/dispatcher.py:71-79`) strips the ends of each part, not the trailing spaces of each line.
- FastMCP 4.2.5 provides `ResponseLimitingMiddleware`, which cuts at a byte boundary (`fastmcp/server/middleware/response_limiting.py:97`).

## Goals / Non-Goals

**Goals:**

- A generated tool table keeps its column heads at 120 columns.
- A JSON list, or a JSON object with a list-valued field, over the bound stays valid JSON and gives a dropped count, when dropping records brings it to 4000 characters or less.
- Text over the bound, and JSON that dropping records cannot bring to 4000 characters or less, ends at a complete line.
- Every text output of a hand-written tool goes through the secret mask and the bound.

**Non-Goals:**

- Change the 4000-character bound.
- Add a dependency or a FastMCP middleware.
- Change the return type of `hydrate_tool_domain`.
- Keep the whitespace of JSON that the bound rewrites.
- Keep JSON valid when dropping records cannot bring it to 4000 characters or less (a scalar, an object with no list field, or an object whose other fields are too large). It takes the line bound and can be invalid JSON.

## Decisions

### One finalizer masks then bounds

Add `_finalize_tool_output(text: str) -> str` to `src/devops_cli/ai/mcp/server.py`. It returns `_bound_output(mask_secrets(text.strip()))`. `_run_mcp_cmd` calls it, and the four hand-written text tools call it. The mask runs first because a mask can change the length of the text; the bound then gives the final 4000-character limit. `hydrate_tool_domain` returns a dictionary and does not call it.

Rejected: a call in each tool without a shared helper. The current defect shows the cost: the hand-written tools return raw text (`src/devops_cli/ai/mcp/server.py:99-140`). A new tool can skip the call again.

Rejected: a FastMCP middleware. `ResponseLimitingMiddleware` cuts at a byte boundary (`fastmcp/server/middleware/response_limiting.py:97`) and gives no dropped count and no mask. A middleware that parses JSON would change every structured result and double-bound the generated tools.

### JSON over the bound keeps a record boundary

`_bound_output` parses the text with `json.loads` only when the text is over the bound. A JSON list becomes `{"records": <kept>, "_meta": {"dropped": <n>}}`. A JSON object keeps its fields; the bound drops items from the end of its list-valued field, longest list first, and adds `_meta.dropped`. If the object already has a `_meta` dictionary, the bound adds the key; if `_meta` is not a dictionary, it replaces it. A binary search finds the largest kept list that fits. If the text is over the bound even with an empty list, or the value has no list, the text takes the line bound. JSON that fits stays unchanged.

Rejected: the character cut. The probe gives `JSONDecodeError` at char 4001.

Rejected: wrap an object as `{"records": [<object>], ...}`. The wrapper adds size and drops no record, so it cannot bring a large object under the bound.

### Text over the bound ends at a line

`_bound_output` keeps the longest prefix that ends at a newline and fits with `DEFAULT_TRUNCATION_SUFFIX`, then appends the suffix. If no complete line fits, it returns the suffix alone. The result has no partial line and at most 4000 characters.

Rejected: the character cut. It leaves a partial line.

### The child gets a wide terminal

Add `CONST_MCP_CHILD_COLUMNS = 160` to `src/devops_cli/config/constants.py`. `_run_child` sets `"COLUMNS": str(CONST_MCP_CHILD_COLUMNS)` in the child environment and overrides a caller value. `_combine_output_parts` applies `line.rstrip()` to each line of each part. The generated tool path then returns whole column heads and no trailing padding.

Rejected: `COLUMNS=80`. The Rich 15.0.0 probe cuts `Namespace` to `Namespace…` for a 121-column table.

Rejected: `COLUMNS=200`. The issue probe gives 1673 padding characters of 2662 at 80 columns; a wider value adds more padding. 160 fits a 120-column table, and the trailing-space strip removes the padding.

## Risks / Trade-offs

- JSON is re-serialized, so its whitespace changes → clients parse JSON, and the tests use `json.loads`.
- Dropped records lose data → `_meta.dropped` gives the count, and the client can ask for less data.
- `mask_secrets` changes a JSON string → the result stays valid JSON in the common case; if the parse fails after masking, the line bound returns text.
- A JSON value over the bound with no droppable record list gets line-bound text, not JSON → the issue names `prometheus_query` and `brain_search`, and both hold a list; the spec names this case in a scenario.
- 160 columns adds padding to a narrow table → `_combine_output_parts` removes the trailing spaces of each line.

## Rejected alternatives

- FastMCP `ResponseLimitingMiddleware` alone: it cuts at a UTF-8 byte boundary (`fastmcp/server/middleware/response_limiting.py:97`), gives no dropped count, and does not mask or set `COLUMNS`.
- The character cut: the JSON probe raises `JSONDecodeError` at char 4001.
- `COLUMNS=80`: the Rich 15.0.0 probe prints `Namespace…` for a 121-column table.
- Per-tool calls: the hand-written tools return raw text today (`src/devops_cli/ai/mcp/server.py:99-140`).
