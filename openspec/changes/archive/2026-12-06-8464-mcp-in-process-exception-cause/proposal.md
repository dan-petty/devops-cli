# Proposal: #8464

## Why

When an in-process MCP tool command callback raises an exception, Click's `CliRunner.invoke()` catches it under the default `catch_exceptions=True`, stores it on `Result.exception`, and sets exit code `1`. `InProcessDispatcher._dispatch_typer` ignored `res.exception` and returned `(1, "no output captured")` without emitting the `#5457` warning record or returning the masked error cause (`_format_in_process_error`).

## What Changes

- Extract `_dispatch_error_response(exc, sub_args, app)` in `src/devops_cli/ai/mcp/dispatcher.py` to log the `#5457` warning record (`In-process dispatch failed (<tool>): <Class>`) and format the masked, bounded cause (`_format_in_process_error(exc)`).
- Inspect `res.exception` in `_dispatch_typer`: when `isinstance(res.exception, Exception)` (excluding `SystemExit` produced by normal `typer.Exit` / `sys.exit` non-zero exits), return exit code `1` with any captured pre-exception output followed by `_dispatch_error_response(...)`.
- Add callback-exception tests (`RuntimeError` with secret, pre-exception output preservation, and `typer.Exit(code=2)` handling) in `tests/ai/mcp/test_mcp_dispatch_logging.py`.

## Capabilities

- `mcp-tool-secrets`

## Impact

- In-process MCP calls whose command callbacks raise an exception now return `In-process execution error: <Class>: <masked_first_line>` (preserving prior output) and emit the `#5457` warning record for Loki monitoring (`#6237`).
- Normal non-zero `typer.Exit` exits (`SystemExit` in `Result.exception`) remain unaffected.

## Feasibility

- Verified against `src/devops_cli/ai/mcp/dispatcher.py` (`_invoke_on_thread`, `_dispatch_typer`, `_format_in_process_error`), Click 8.5.1 `CliRunner.invoke` behavior (`Result.exception`), and live fail-first reproduction in `tests/ai/mcp/test_mcp_dispatch_logging.py`.

## Existing Tool Considered

Uses Click (`pallets/click`), already in use by the repository, which captures command callback exceptions into `Result.exception`. No additional library handles `mask_secrets` error formatting and `#5457` warning logging; the change uses `_format_in_process_error` and `_dispatch_tool_label` directly (~0 extra dependencies, ~20 lines changed).
