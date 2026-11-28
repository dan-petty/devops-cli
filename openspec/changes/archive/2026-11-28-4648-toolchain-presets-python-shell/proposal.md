# Proposal: #4648

## Why
The toolchain registry (`src/devops_cli/roadmap/toolchains.py`) currently holds only `devops-cli` and `neutral`. Implement runs in Python and shell repositories cannot run their linter (`ruff`, `shellcheck`) or tests (`pytest`), and no test verifies that the programs named by toolchain presets exist in `RUNNER_TOOLS`.

## What Changes
- Add `PYTHON_PRESET` (`python`: `ruff check .` static check, `pytest {tests}` test command, `test_selection=True`) and `SHELL_PRESET` (`shell`: `shellcheck` static check, `test_command=None`, `test_selection=False`) to `src/devops_cli/roadmap/toolchains.py` and register both in `PRESETS`.
- Define `BIN_SHELLCHECK` in `src/devops_cli/config/commands.py`.
- Add `tests/roadmap/test_roadmap_toolchains.py` verifying `PRESETS["python"]`, `PRESETS["shell"]`, and that every program named by any preset command (stripping a leading `uv run`) is in `RUNNER_TOOLS` and not in `NOT_IN_RUNNER`.

## Capabilities
- `toolchain-preset`: add `python` and `shell` presets and verify preset commands against `RUNNER_TOOLS`.

## Impact
- `src/devops_cli/config/commands.py`: add `BIN_SHELLCHECK`.
- `src/devops_cli/roadmap/toolchains.py`: add `PYTHON_PRESET`, `SHELL_PRESET`, and export them in `PRESETS` and `__all__`.
- `tests/roadmap/test_roadmap_toolchains.py`: offline unit tests for presets and `RUNNER_TOOLS` membership.

## Feasibility
Verified directly against `src/devops_cli/roadmap/toolchains.py`, `src/devops_cli/roadmap/runner_tools.py` (`pytest`, `ruff`, and `shellcheck` are all present in `RUNNER_TOOLS` and absent from `NOT_IN_RUNNER`), and `src/devops_cli/roadmap/project_profile.py`.

## Existing Tool Considered
Alternatives check on #4648 recorded `partly` for `jdx/mise` (`https://github.com/jdx/mise`), noting it covers tool installs but lacks the project's `toolchains.py` preset registry and `RUNNER_TOOLS` checks.
