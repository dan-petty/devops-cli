# Spec Delta

## ADDED Requirements

### Requirement: A failed render names the failing line and the command

When the `copier` render fails, the baseline reason SHALL hold each output line that starts with `error:` or `fatal:`, then the `Command line:` line, with the plumbum `| ` indent removed. When no such line exists, it SHALL hold the last line. It SHALL cut the result to `CONST_MAX_ERROR_DETAIL_LENGTH` and mask secrets.

#### Scenario: A git fetch failure with a ref line

- **WHEN** a test in `tests/github/onboard/test_onboard_baseline.py` gives the render a failed run whose stderr ends with `Command line: | git remote update --prune`, a `| error: ...` line and a last `| * [new ref] ...` line
- **THEN** the baseline error message holds the `error:` line and the git command, holds no `| ` indent and no ref line; the test input holds an `error:` line and a git command line that together are longer than `CONST_MAX_ERROR_DETAIL_LENGTH`, and the detail after the `(exit N): ` prefix of the message is exactly `CONST_MAX_ERROR_DETAIL_LENGTH` characters long (the constant bounds the detail only, the fixed prefix of the message is not part of the bound); `uv run pytest tests/github/onboard/test_onboard_baseline.py -q` passes

#### Scenario: A failure with no error line

- **WHEN** a test in the same file gives the render a failed run whose output holds no `error:`, `fatal:` or `Command line:` line
- **THEN** the baseline error message holds the last line, and `uv run pytest tests/github/onboard/test_onboard_baseline.py -q` passes
