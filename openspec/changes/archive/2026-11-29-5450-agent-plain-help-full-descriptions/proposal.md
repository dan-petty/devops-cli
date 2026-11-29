# Proposal: #5450

## Why

Automated agent callers invoke `devops ... -h` / `--help` frequently, and Typer's Rich box formatting inflates help output 2 to 4 times without adding information. At the same time, Click's default plain group help truncates every subcommand description to its first sentence and 80 columns (`...`). Moreover, help requests are not yet counted in live telemetry (`devops_cli_help_requests_total`).

## What Changes

1. Default `TYPER_USE_RICH=0` for agent callers (`is_agent_caller()`) when the user has not set `TYPER_USE_RICH` (both in `entry.main()` before Typer loads and dynamically via `_use_rich_help()` in `src/devops_cli/core/cli.py`). Person callers and explicit `TYPER_USE_RICH=1` still get Rich output.
2. Override `UsageTaggedGroup.format_commands` in `src/devops_cli/core/cli.py` so plain group help renders the full first paragraph of each command description without sentence or width truncation (`...`).
3. Add counter `HELP_REQUESTS_TOTAL` (`devops_cli_help_requests_total`) in `src/devops_cli/telemetry/instruments.py` with `command_path` and `caller` labels, emit it once per help invocation inside `UsageRecordingGroup` / `UsageTaggedGroup` / `UsageTaggedCommand`, and document it in `src/devops_cli/docs/generator.py` / `docs/TELEMETRY.md`.
4. Update the usage-error box parser in `tests/core/test_usage_hints.py` so plain Click usage errors (`Error: ...`) are parsed alongside Rich boxes.

## Capabilities

### Modified Capabilities

- `command-telemetry`: Require agent callers to receive plain help with full first-paragraph command descriptions while preserving Rich help for people and explicit `TYPER_USE_RICH=1`, count help requests in `devops_cli_help_requests_total`, and accept plain Click usage errors in parsers.

## Impact

- Code: `src/devops_cli/entry.py`, `src/devops_cli/core/cli.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/telemetry/usage_errors.py`, `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`
- Tests: `tests/core/test_usage_hints.py`, `tests/core/test_plain_help.py` (new)

## Feasibility

Confirmed against `src/devops_cli/entry.py`, `src/devops_cli/core/caller.py`, `src/devops_cli/core/cli.py`, `typer.core` (`0.29.3`), and `tests/core/test_usage_hints.py`. Notice `typer.core.HAS_RICH` is evaluated at import time, so setting `TYPER_USE_RICH=0` in `entry.py` handles CLI subprocesses while `_use_rich_help()` + syncing `typer.core.HAS_RICH` inside `UsageRecordingGroup.main` ensures in-process callers and tests respect caller markers and `TYPER_USE_RICH` consistently.

## Existing Tool Considered

Uses Typer's built-in `TYPER_USE_RICH` switch (`fastapi/typer`) and `detect_agent` (already installed for `agent_tool()`), adding only the non-truncating `format_commands` override and `HELP_REQUESTS_TOTAL` counter.
