# Proposal: #4405

## Why
`devops ci` currently warns on the 300 s budget only for the `test` check, and prints that warning as plain terminal text that GitHub Actions hides from the pull request check page. When another gate step such as `typecheck` exceeds 300 s, no warning appears. In addition, the test row passes `--durations=10`, which hides slower blocks in larger suites such as `tests/roadmap/`.

## What Changes
- Report every check whose duration exceeds `CONST_CI_TEST_BUDGET_SECONDS` (300 s) in one over-budget finding that names each slow check and states the 300 s budget (`5m` / `300 s`).
- Emit that finding as a GitHub Actions `::warning::` workflow command via `write_stdout` so it renders on the pull request check page, while printing nothing when all checks finish at or below 300 s.
- When `test` is over budget and reports pytest durations, continue listing the slowest tests below the warning.
- Raise `CONST_CI_SLOWEST_TESTS_SHOWN` from `10` to `50` so the test row passes `--durations=50` to pytest.

## Capabilities
- `ci-gate-rows`: extend over-budget warning reporting to all slow CI checks as a `::warning::` workflow command, and pass `--durations=50` in the `test` row.

## Impact
- `src/devops_cli/commands/ci.py`: generalize `_warn_when_over_budget`.
- `src/devops_cli/config/constants.py`: set `CONST_CI_SLOWEST_TESTS_SHOWN = 50`.
- `src/devops_cli/lang/en/messages.py`: replace test-only `test_budget_exceeded` template with general over-budget check finding + slowest-tests heading.
- `tests/commands/test_ci.py`: update budget warning tests for any slow check, `::warning::` prefix, and quiet-within-budget behavior, and keep `test_test_selection.py` verifying `--durations=50`.

## Feasibility
Verified directly in source: `_warn_when_over_budget` lives at `src/devops_cli/commands/ci.py:1597`, `--durations={CONST_CI_SLOWEST_TESTS_SHOWN}` is constructed at `src/devops_cli/commands/ci.py:762`, and `CONST_CI_SLOWEST_TESTS_SHOWN` and `CONST_CI_TEST_BUDGET_SECONDS` are defined at `src/devops_cli/config/constants.py:739-740`.

## Existing Tool Considered
Alternatives check on #4405 is `not-applicable`. Uses pytest's built-in `--durations=50` flag and GitHub Actions `::warning::` workflow commands rather than adding a separate timing harness (~40k tokens to build and ~10k tokens/month to maintain).
