# Proposal: #5457

## Why
When `InProcessDispatcher._dispatch_typer` catches an exception, it logs and returns only `type(exc).__name__`. Agents calling MCP tools receive `In-process execution error: ValueError` with no context to act on, and operators cannot count MCP errors by tool in Loki.

## What Changes
- Return `In-process execution error: <Class>: <masked_first_line>` (or `In-process execution error: <Class>` when empty), passing the first line through `mask_secrets` before cutting to 200 characters.
- Log one warning record containing the resolved `devops` tool label (or `unknown`) and exception class name, without logging exception message text.
- Add tests covering the exception message, multiline/length bounding, mask-before-cut behavior, and warning log fields.

## Capabilities
- `mcp-tool-secrets` (modified)

## Impact
- `src/devops_cli/ai/mcp/dispatcher.py`: error formatting and warning logging in `InProcessDispatcher._dispatch_typer`.
- `tests/ai/mcp/test_mcp_dispatcher.py` and `tests/ai/mcp/test_mcp_dispatch_logging.py`: regression tests proving the bug on `origin/main` and verifying masking/logging guarantees.

## Feasibility
Confirmed against `src/devops_cli/ai/mcp/dispatcher.py` (lines 300-303) and `src/devops_cli/security/sanitizer.py` (`mask_secrets`, line 468).

## Existing Tool Considered
`mask_secrets` in `src/devops_cli/security/sanitizer.py` already masks credential patterns in MCP tool output. Reusing it avoids adding any external dependency (~0.05M tokens to implement, near zero maintenance cost).
