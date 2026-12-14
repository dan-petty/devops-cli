# Design

## Context

See proposal.md for the problem.

- `CONST_MCP_MAX_COMMAND_OUTPUT_CHARS` is 4000 (`src/devops_cli/config/constants.py:577`).
- `DEFAULT_TRUNCATION_SUFFIX` is `\n...[truncated due to context budget]` (`src/devops_cli/config/defaults.py:474`).
- `_bound_output` (`src/devops_cli/ai/mcp/server.py:64-68`) cuts at a character index.
- `_run_mcp_cmd` (`src/devops_cli/ai/mcp/server.py:71-84`) masks the child output and calls `_bound_output`. Generated tools use it (`src/devops_cli/ai/mcp/generator.py:826`).
- The hand-written text tools (`src/devops_cli/ai/mcp/server.py:99-140`) return raw text.
- The dispatcher sets only `DEVOPS_CLI_MCP_CALL` (`src/devops_cli/ai/mcp/dispatcher.py:194`). `_combine_output_parts` (`src/devops_cli/ai/mcp/dispatcher.py:71-79`) strips the ends of each part, not the trailing spaces of each line.

## Goals / Non-Goals

**Goals:**

- A generated tool table keeps its column heads at 120 columns.
- A JSON list, or a JSON object with a list-valued field, over the bound stays valid JSON and gives a dropped count, when dropping records brings it to 4000 characters or less.
- Other text over the bound ends at a complete line.
- Every text output of a hand-written tool goes through the secret mask and the bound.

**Non-Goals:**

- Change the 4000-character bound, add a dependency, or add a FastMCP middleware.
- Change the return type of `hydrate_tool_domain`, or change a resource.
- Keep the whitespace of JSON that the bound rewrites.

## Decisions

### One finalizer masks then bounds

Add `_finalize_tool_output(text: str) -> str` to `src/devops_cli/ai/mcp/server.py`. It returns `_bound_output(mask_secrets(text.strip()))`, and it imports `mask_secrets` from `devops_cli.security.sanitizer` inside the function, as `_run_mcp_cmd` does today, so a test replaces `devops_cli.security.sanitizer.mask_secrets`. `_run_mcp_cmd` and the four hand-written text tools call it. The mask runs first because a mask can change the length of the text.

Rejected: a call in each tool without a shared helper. A new tool can skip the call again, as the hand-written tools do today.

Rejected: a FastMCP middleware. `ResponseLimitingMiddleware` cuts at a byte boundary and gives no dropped count and no mask.

### JSON over the bound keeps a record boundary

`_bound_output` parses the text with `json.loads` only when the text is over the bound. It serializes JSON with `json.dumps(value, separators=(",", ":"), ensure_ascii=False)` and counts the characters of that text, `_meta` included.

- A JSON list becomes `{"records": <kept>, "_meta": {"dropped": <n>}}`.
- A JSON object drops items from the end of its longest list-valued field and sets `_meta` to `{"dropped": <n>}`. Its other fields stay whole.
- A binary search finds the largest kept list that fits.
- If the text is still over the bound with the list empty, or the value has no list, the line bound cuts the original masked text, not the serialization.

Rejected: the character cut. The probe gives `JSONDecodeError` at char 4001.

### Text over the bound ends at a line

`_bound_output` keeps the longest prefix that ends before a newline and fits with `DEFAULT_TRUNCATION_SUFFIX`, then appends the suffix. If no complete line fits, it returns the suffix alone.

### The child gets a wide terminal

Add `CONST_MCP_CHILD_COLUMNS = 160` to `src/devops_cli/config/constants.py`. `_run_child` sets `"COLUMNS": str(CONST_MCP_CHILD_COLUMNS)` in the child environment. `_combine_output_parts` applies `line.rstrip()` to each line of each part.

Rejected: `COLUMNS=80`. It cuts `Namespace` to `Namespace…` for a 121-column table.

## Risks / Trade-offs

- JSON is re-serialized, so its whitespace changes. Clients parse JSON, and the tests use `json.loads`.
- Dropped records lose data. `_meta.dropped` gives the count.
- JSON that dropping records cannot bring under the bound gets line-bound text, not JSON.
- 160 columns adds padding to a narrow table. `_combine_output_parts` removes the trailing spaces of each line.
