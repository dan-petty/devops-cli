# Design

## Decisions

- **Localize snapshot isolation in `_assert_usage_error_snapshot`**: Clear color override env vars (`FORCE_COLOR`, `PY_COLORS`, `CLICOLOR`, `CLICOLOR_FORCE`), pin `COLUMNS="250"`, `NO_COLOR="1"`, `TERM="dumb"`, `TYPER_USE_RICH="1"`, restore `typer.rich_utils.FORCE_TERMINAL = False`, and call `reset_usage_hint_caches()` inside `tests/telemetry/test_usage_errors.py` directly before `cli("gh", "prr", "list")` so the snapshot test passes deterministically in any mixed test order.

## Rejected alternatives

- **Modifying global test harness fixtures in `tests/conftest.py` alone**: Rejected to keep isolation explicit and localized to the snapshot helper and its regression tests in `tests/telemetry/test_usage_errors.py` without perturbing unrelated tests.
