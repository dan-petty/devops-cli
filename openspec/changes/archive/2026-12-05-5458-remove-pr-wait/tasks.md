# Tasks: #5458

## 1. Remove second pr wait command path (behavior)

- [x] 1.1 Write `tests/commands/test_pr_wait_removed.py` verifying `devops pr wait 1` and `devops gh pr wait 1` exit 2 with `No such command 'wait'` and observing it fail on the base (`2 failed, 1 passed` before removing the decorator).
  - Verification: `$ uv run pytest tests/commands/test_pr_wait_removed.py -q`
- [x] 1.2 Remove `@app.command("wait")` from `monitor_pr_command` (`src/devops_cli/commands/pr.py`), update `tests/commands/test_pr_dry_run.py` and `tests/commands/test_cli_format_adoption.py`, and re-run affected test suites.
  - Verification: `$ uv run pytest tests/commands/test_pr_wait_removed.py tests/commands/test_pr_dry_run.py tests/commands/test_cli_format_adoption.py tests/core/test_docs_command_resolver.py tests/commands/test_all_commands_help_dryrun.py -q`

## 2. Regenerate docs and update dry-run spec (docs)

- [x] 2.1 Remove the `devops pr wait` reference in `CONTRIBUTING.md`, regenerate CLI documentation with `uv run devops docs generate`, and verify `uv run devops docs check` and `tests/docs/test_docs.py`.
  - Verification: `$ uv run devops docs check && uv run pytest tests/docs/test_docs.py -q`

## Workflow follow-up

- Post-release 14-day telemetry verification (`cli_usage_error` < 5 and zero `devops_cli_subcommand_duration_seconds` points for `pr wait`) is tracked in #6496.
