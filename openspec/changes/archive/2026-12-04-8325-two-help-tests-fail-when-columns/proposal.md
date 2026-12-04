# Proposal

## Why

The two help tests read the caller and the terminal of the shell that runs them (#8325). Two shell settings break them:

- An agent shell sets `AI_AGENT` or `CLAUDECODE`. `_use_rich_help` in `src/devops_cli/core/cli.py` (#5450) then returns False, and the CLI prints plain Click help. Click caps the plain help at 80 columns and ignores `COLUMNS`, so `Prometheus metrics scraping` wraps. This is the trigger of the issue, and it explains why `COLUMNS=200` also fails.
- A shell that sets `FORCE_COLOR` forces a terminal. `tests/conftest.py` sets `typer.rich_utils.FORCE_TERMINAL = None`, `None` leaves Rich's own `FORCE_COLOR` check in charge, and with `TERM=dumb` the help panel reports 80x25 and ignores `COLUMNS`.

## What Changes

- `tests/conftest.py` adds `TYPER_USE_RICH=1` to its `_TERMINAL_ENV`. `TYPER_USE_RICH` is an existing switch, and an explicit value wins over the caller check. Every test then reads Rich help at the width of `COLUMNS`, for a person and for an agent.
- `tests/conftest.py` sets `typer.rich_utils.FORCE_TERMINAL` to `False`, at import and in `reset_dry_run_state`, so a forced terminal does not reach the help panel.
- A new guard module `tests/commands/test_help_width.py` fails when a help text depends on the caller or on the shell. The tests that check plain help for an agent already remove `TYPER_USE_RICH` themselves, so they keep their meaning.
- `tests/output/test_output.py` reads the new `FORCE_TERMINAL` value in the #1041 test.
- The floor names its refusing port for telemetry in the process environment for the whole run, so a thread that exports after its test reaches that port and not the default collector at `localhost:4318` (#8325).

## Capabilities

This change adds no capability and modifies none. It changes test support and tests, and no consumer observes a behavior.

## Impact

- `tests/conftest.py`: `_TERMINAL_ENV` and the two assignments of `FORCE_TERMINAL` with their comment.
- `tests/commands/test_help_width.py`: new guard tests for `infra --help` and `sandbox metrics --help`.
- `tests/output/test_output.py`: the #1041 test reads the new value.
- `tests/invariants/test_hermetic_floor.py`: the test of the export of a thread that outlives its test.
- `tests/conftest.py`: the refusing port that `unserved_side_channel_port` names for telemetry.
- `docs/TESTING.md`: the line that gives the side channels of the floor.
- No product code changes: the CLI keeps its agent check and keeps reading the terminal of the person.

## Feasibility

- Cause checked in a clone of the PR head, in an agent shell (`CLAUDECODE` and `AI_AGENT` set): `COLUMNS=0 uv run pytest -n 0` on the two tests printed `2 failed`, and the output starts with `Usage: devops sandbox metrics [OPTIONS]`, the plain Click form.
- With the agent markers removed, `COLUMNS=0` printed `2 passed`. With `TYPER_USE_RICH=1` and the agent markers still set, it printed `2 passed`. So the agent check is the trigger of the issue.
- With the agent markers removed, `COLUMNS=0 FORCE_COLOR=1` printed `1 failed, 1 passed`. So the forced terminal is a second, separate dependence.
- The change of this plan was tried in the clone: with `TYPER_USE_RICH=1` in `_TERMINAL_ENV` and `FORCE_TERMINAL = False`, the two tests printed `2 passed` for `COLUMNS=0`, for `COLUMNS=0 FORCE_COLOR=1` and for `COLUMNS=200 GITHUB_ACTIONS=true`, in the agent shell.
- The same trial ran `tests/core/test_plain_help.py`, `tests/core/test_usage_hints.py`, `tests/core/test_caller.py`, the infra, tf and gh command tests that use `agent_caller`. Only the #1041 test in `tests/output/test_output.py` failed, and group 2 updates it.
- The check `Tests & Coverage (shard 4 of 6)` of the pull request failed at the teardown of `test_the_work_of_the_step_runs_in_a_daemon_thread_that_cannot_hold_the_interpreter` with `network edge reached without a fake — ... 127.0.0.1:4318 (devops-otel_0)`. A thread that records a metric after its test makes that reach. The new test of `tests/invariants/test_hermetic_floor.py` prints the same message on the base.
- The first check of the implementation is `uv run devops ci test tests/commands/test_help_width.py`: it fails on the base and passes after the change.
- The second check is `uv run devops ci test tests/output/test_output.py`: it passes after the group updates the #1041 test.

## Existing Tool Considered

Typer and Click already offer `TYPER_USE_RICH` (and `FORCE_TERMINAL` in Typer's `rich_utils`). The change sets them in the test support and builds no code of its own, so the cost is 0 tokens and no elapsed time. The change deletes no internal code.
