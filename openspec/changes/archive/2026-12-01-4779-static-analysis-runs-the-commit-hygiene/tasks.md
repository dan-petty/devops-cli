# Tasks

## 1. Add the hooks row, its help and the runner tool reason

Kind: behavior. Reads: `src/devops_cli/commands/ci.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/runner_tools.py`, `tests/commands/test_ci_row_commands.py`, `tests/roadmap/test_roadmap_runner_tools.py`. Changes: `src/devops_cli/commands/ci.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/runner_tools.py`, `tests/commands/test_ci_row_commands.py`.
Adds: `_ROW_HELP`

- [x] 1.1 `tests/commands/test_ci_row_commands.py` holds two new tests, `test_the_hooks_row_runs_the_manual_stage_command` and `test_the_help_of_the_hooks_row_states_that_a_local_run_changes_files`; they fail until `get_check_spec` gives the `hooks` row its command and `_ROW_HELP` gives it its help. The existing `test_a_tool_that_a_row_starts_names_that_row_as_a_reason` in `tests/roadmap/test_roadmap_runner_tools.py` fails until `pre-commit` names `ci:hooks`
  - Verification: `$ uv run devops ci test tests/commands/test_ci_row_commands.py tests/roadmap/test_roadmap_runner_tools.py` fails on the base
- [x] 1.2 Write the two failing tests in `tests/commands/test_ci_row_commands.py` first. The first test reads `get_check_spec` and `CHECK_ROW_NAMES` in `src/devops_cli/commands/ci.py`, runs the row through the `process_fake` fixture with a failed `ProcessAnswer` that holds a diff, and asserts exit code 1 and the diff in the output. The second test reads the help that `_row_command` gives the `hooks` row through the `_ROW_HELP` map. Then add `hooks` after `hadolint` in `CONST_CI_CHECK_ROW_NAMES` of `src/devops_cli/config/constants.py`. Add the row to `get_check_specs()` of `src/devops_cli/commands/ci.py` after the hadolint row, with the command `uv run pre-commit run --all-files --hook-stage manual --show-diff-on-failure`, the display title `pre-commit hygiene hooks`, the span `ci.step.hooks` and the metric step `hooks`. Add the module map `_ROW_HELP` with the key `hooks` and read it in `_row_command` and in `_register_row_commands` in place of the generated text. Then name `ci:hooks` in the `pre-commit` entry of `RUNNER_TOOLS` in `src/devops_cli/roadmap/runner_tools.py`, next to `ci:hadolint`
  - Verification: `$ uv run devops ci test tests/commands/test_ci_row_commands.py tests/roadmap/test_roadmap_runner_tools.py` passes

## 2. Give the nine hygiene hooks the manual stage

Kind: other. Reads: `.pre-commit-config.yaml`, `tests/invariants/test_workflow_contracts.py`. Changes: `.pre-commit-config.yaml`, `tests/invariants/test_workflow_contracts.py`.

- [x] 2.1 In `.pre-commit-config.yaml`, give `trailing-whitespace`, `end-of-file-fixer`, `mixed-line-ending`, `check-yaml`, `detect-private-key`, `check-merge-conflict`, `check-toml`, `check-json` and `ruff-format` the line `stages: [pre-commit, manual]`. Give `check-added-large-files` the line `stages: [pre-commit]`. Give `ruff-check` no line. In `tests/invariants/test_workflow_contracts.py`, name `check-added-large-files` as the one hook with `stages: [pre-commit]`
  - Verification: `$ uv run devops ci --check --only hooks` passes

## 3. Cache the hook environments in Static Analysis

Kind: other. Reads: `.github/actions/setup-toolchain/action.yml`. Changes: `.github/actions/setup-toolchain/action.yml`.

- [x] 3.1 Add `~/.cache/pre-commit` to the default `tooling-cache-paths` of `.github/actions/setup-toolchain/action.yml`, after `.ruff_cache`, and add `.pre-commit-config.yaml` to the `hashFiles` call of the cache key
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor` passes

## 4. Say that the row changes files, and regenerate the command documents

Kind: other. Reads: `src/devops_cli/commands/ci.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `docs/SDLC.md`. Changes: `src/devops_cli/commands/ci.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `docs/SDLC.md`, `docs/CLI_REFERENCE.md`, `docs/commands/ci.md`, `docs/MCP_TOOLS.md`.

- [x] 4.1 Move the help of the `hooks` row and its title to the language catalog, say in the help of `--check` that the `hooks` row still changes files, describe the row and its stage in `docs/SDLC.md`, and run `uv run devops docs generate`
  - Verification: `$ uv run devops ci docs` passes

## 5. Update the MCP tool listing snapshot

Kind: other. Reads: `tests/ai/mcp/test_mcp_tool_listing.py`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`. Changes: `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`.

- [x] 5.1 Update `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json` with `uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_listing.py --snapshot-update`. Read the diff of that file: only the descriptions of `--check`, `--only` and `--skip` change
  - Verification: `$ uv run devops ci test tests/ai/mcp/test_mcp_tool_listing.py` passes

## Criteria

- Group 2: Static Analysis shows the row and passes on `main`.
- Group 1: In a test repository, a file with no final newline makes the row fail and show the diff.
- Group 3: The Static Analysis job takes at most 10 s more with a warm cache (4.4-5.5 s measured for the run).
- Group 2: The manual stage does not change a file that has an unused import.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
