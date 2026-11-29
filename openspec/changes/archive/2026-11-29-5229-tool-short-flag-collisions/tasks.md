# Tasks

## 1. Remove conflicting wrapper short flags and enforce short-flag alignment

Kind: behavior.

- [x] 1.1 Write failing test in `tests/core/test_tool_short_flags.py` verifying that the five wrapper commands omit `-t`/`-f` (`scan trivy`), `-c` (`test run`), `-s` (`test load`), `-t` (`k8s stream-logs`), and `-l` (`gh metrics`), and that the collision checker catches both mismatched short flags and devops-owned short flags while allowing aligned short flags.
  - Verification: `uv run pytest -n 0 tests/core/test_tool_short_flags.py`
- [x] 1.2 Remove `-t`/`-f` on `scan trivy` (`src/devops_cli/commands/scan.py`), `-c` on `test run` and `-s` on `test load` (`src/devops_cli/commands/test_cmd.py`), `-t` on `k8s stream-logs` (`src/devops_cli/commands/k8s/diagnostics.py`), and `-l` on `gh metrics` (`src/devops_cli/commands/gh.py`), keeping all long options intact.
  - Verification: `uv run pytest -n 0 tests/core/test_tool_short_flags.py`
- [x] 1.3 Create `src/devops_cli/core/tool_short_flags.py` with versioned tool short-flag records and the Typer/Click command-tree collision checker, and verify all tests pass.
  - Verification: `uv run pytest -n 0 tests/core/test_tool_short_flags.py`

## 2. Regenerate CLI documentation

Kind: other.

- [x] 2.1 Regenerate Markdown CLI command docs after option changes and validate `docs` and other CI gates.
  - Verification: `uv run devops ci docs`
