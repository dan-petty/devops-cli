# Design

## Decisions

1. **Both import-time env default in `entry.py` and runtime check in `core/cli.py`**: Set `os.environ["TYPER_USE_RICH"] = "0"` in `entry.main()` before importing `devops_cli.main` when `"TYPER_USE_RICH"` is unset and `is_agent_caller()` is true. In addition, evaluate `_use_rich_help()` dynamically inside `UsageTaggedCommand.format_help`, `UsageTaggedGroup.format_help`, and `UsageRecordingGroup.main` (temporarily syncing `typer.core.HAS_RICH` with restore in `finally`) so in-process invocations (`CliRunner`, MCP, tests switching env markers) honour agent vs person markers and user-set `TYPER_USE_RICH`.
2. **Full first paragraph in `UsageTaggedGroup.format_commands`**: Extract the full first paragraph via `inspect.cleandoc(...).split("\n\n")[0]` with single linebreaks joined by spaces (matching Rich's `_make_command_help`) instead of calling Click's `get_short_help_str(limit)`, which stops at `.` and truncates with `...`.
3. **De-duplicated help counter `devops_cli_help_requests_total`**: Emit `HELP_REQUESTS_TOTAL` once per `UsageRecordingGroup.main` invocation when `format_help` renders help for a valid command/group (`command_path` stripped of leading `devops`, `caller` from `usage_caller()`), flushing metrics before exit.
4. **Accept plain Click errors in `_hint_after_box`**: When no Rich box trailer (`╰─+╯`) exists, match the Click `Error: ...` line before reading trailing hints.

## Rejected alternatives

- **Setting `max_content_width` alone**: Click's `get_short_help_str` still truncates to the first sentence ending in `.`.
- **Disabling Rich unconditionally**: Breaks Rich output expectations for interactive person callers and snapshots (`test_the_error_box_and_the_exit_code_of_a_usage_error_stay_the_same`).
