# Design

## Decisions
- **One workflow command for all over-budget checks**: Collect `[res for res in results if res.duration_seconds > CONST_CI_TEST_BUDGET_SECONDS]`. When non-empty, emit one line via `write_stdout(f"::warning::{finding}\n")` listing `<name> (<duration>)` for each slow check along with both `format_duration(CONST_CI_TEST_BUDGET_SECONDS)` (`5m`) and `{int(CONST_CI_TEST_BUDGET_SECONDS)} s` (`300 s`). Using `write_stdout` ensures the line starts directly with `::warning::` at column 0 without Rich wrapping or an icon prefix.
- **Slowest tests follow-up**: When `test` is among the over-budget checks and `test_result.stdout` contains a durations report, print `MESSAGES.ci.slowest_tests_heading` and each `slowest_tests(...)` entry below the `::warning::` line.
- **Fifty slowest tests constant**: Set `CONST_CI_SLOWEST_TESTS_SHOWN = 50` in `src/devops_cli/config/constants.py`. `_resolve_pytest_cmd` reads this constant, updating both unsharded and sharded `test` commands.

## Rejected alternatives
- **Separate GitHub Actions annotation step in `ci.yml`**: Rejected because it duplicates check names and the 300 s budget constant in workflow YAML.
- **Keep `--durations=10`**: Rejected because the issue and refine design specifically require `--durations=50` to expose the slowest block in `tests/roadmap/`.
