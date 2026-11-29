# Design

## Decisions
- **Mask before bounding**: Extract the first line of `str(exc)`, pass it through `mask_secrets`, and then slice to 200 characters. Masking before slicing prevents a credential spanning index 200 from bypassing pattern redaction.
- **Return message without logging caller data**: Keep the existing clear-text logging boundary recorded in `src/devops_cli/ai/mcp/dispatcher.py`. Log only the top-level tool label and exception class at warning level so Loki counts errors by tool without risking CodeQL clear-text logging alerts.
- **Resolve tool label against registered CLI commands**: Match `sub_args[0]` against known Typer command/group names on `app`, falling back to `unknown`, so malformed invocations or flags never enter log records.

## Rejected alternatives
- **Cut before masking**: Rejected because a token crossing the 200-character boundary could leave an unmasked prefix.
- **Log the masked exception message**: Rejected per the dispatcher's clear-text logging guard comment because CodeQL does not treat `mask_secrets` as a log sanitizer barrier.
- **Add `tool_name` to `McpDispatcher.dispatch`**: Rejected to preserve the existing protocol signature across all callers and fakes.
