# Proposal: #8299

## Why

`test_the_error_box_and_the_exit_code_of_a_usage_error_stay_the_same` in `tests/telemetry/test_usage_errors.py` failed intermittently in a mixed pytest run when prior tests mutated terminal width, color environment variables, Typer `FORCE_TERMINAL`, or cached usage-hint indices before invoking `cli("gh", "prr", "list")`.

## What Changes

- Extract `_assert_usage_error_snapshot` in `tests/telemetry/test_usage_errors.py` that pins `COLUMNS="250"`, `NO_COLOR="1"`, `TERM="dumb"`, `TYPER_USE_RICH="1"`, clears color override environment variables (`FORCE_COLOR`, `PY_COLORS`, `CLICOLOR`, `CLICOLOR_FORCE`), resets `typer.rich_utils.FORCE_TERMINAL = False`, calls `reset_usage_hint_caches()`, invokes `cli("gh", "prr", "list")`, and asserts the syrupy snapshot.
- Update `test_the_error_box_and_the_exit_code_of_a_usage_error_stay_the_same` to delegate to `_assert_usage_error_snapshot`.
- Add regression tests verifying snapshot isolation after narrow terminal + `FORCE_COLOR=1` and after a prior usage error (`cli("pr", "view", "1", "--repoo")`).

## Capabilities

- None (`skip_specs: true`; test-only isolation fix).

## Impact

- Tests: `tests/telemetry/test_usage_errors.py`.

## Feasibility

- Verified `reset_usage_hint_caches()` already exists in `src/devops_cli/core/usage_hints.py:243` and `tests/conftest.py:892-899` documents the exact terminal/Rich/Typer env state needed for deterministic Rich error boxes.

## Existing Tool Considered

Test-only isolation fix using existing `pytest` `monkeypatch`, `syrupy` snapshot assertions, and `reset_usage_hint_caches()` from `devops_cli.core.usage_hints`. No new dependency or production change is needed.
