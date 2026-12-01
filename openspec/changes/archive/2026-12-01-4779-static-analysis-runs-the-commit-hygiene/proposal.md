# Proposal

## Why

No CI job runs the nine commit hygiene hooks, so a tracked file with a second final newline and an agent push that used `--no-verify` reach `main` unseen (#4779). Static Analysis runs every other static row and none of these hooks.

## What Changes

- Add the `hooks` row after `hadolint` in `get_check_specs()` of `src/devops_cli/commands/ci.py`, with the command `uv run pre-commit run --all-files --hook-stage manual --show-diff-on-failure`.
- Add `hooks` after `hadolint` in `CONST_CI_CHECK_ROW_NAMES` of `src/devops_cli/config/constants.py`, so the tuple stays equal to the row table.
- Add the module map `_ROW_HELP` in `src/devops_cli/commands/ci.py` and read it in `_row_command` and `_register_row_commands`, so the help of the `hooks` row states that a local run changes files.
- Name `ci:hooks` in the `pre-commit` entry of `RUNNER_TOOLS` in `src/devops_cli/roadmap/runner_tools.py`, so the program that the new row starts has its reason.
- Give the nine hygiene hooks `stages: [pre-commit, manual]` in `.pre-commit-config.yaml`. `ruff-check` names no stage, so it stays out of the manual stage.
- Give `check-added-large-files` the line `stages: [pre-commit]`. Its manifest names `manual`, so only this line keeps it out of that stage.
- These lines also take `trailing-whitespace`, `end-of-file-fixer` and `check-added-large-files` out of `pre-push`, where their manifest ran them with no time limit and before `branch-current`.
- Let the one `stages: [pre-commit]` entry that is not redundant pass `tests/invariants/test_workflow_contracts.py`.
- Add `~/.cache/pre-commit` to the default tooling cache paths of `.github/actions/setup-toolchain/action.yml`, and add `.pre-commit-config.yaml` to the key of that cache.
- Say in the help of `--check` that the `hooks` row still changes files, and describe the row and its stage in `docs/SDLC.md`.
- Regenerate `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md` and `docs/commands/ci.md` from the new row and its help.
- Update the MCP tool listing snapshot in `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`, because the `--only` and `--skip` help names the new row.
- Add the requirements of the row, the manual stage and the cache to the `ci-gate-rows` spec delta.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-gate-rows`: The table holds a hooks row that runs the manual stage, The manual stage runs the nine hygiene hooks, The tooling cache restores the pre-commit hook environments

## Impact

- Code: `src/devops_cli/commands/ci.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/runner_tools.py`, `.pre-commit-config.yaml`, `.github/actions/setup-toolchain/action.yml`
- Documents: `docs/CLI_REFERENCE.md`, `docs/commands/ci.md`, `docs/MCP_TOOLS.md`, `docs/SDLC.md`
- Tests: `tests/commands/test_ci_row_commands.py`, `tests/invariants/test_workflow_contracts.py`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`

## Feasibility

- `.pre-commit-config.yaml` sets `default_stages: [pre-commit]`. pre-commit applies that list only to a hook whose manifest names no stage. The manifest of `pre-commit-hooks` v6.0.0 gives `check-added-large-files`, `end-of-file-fixer` and `trailing-whitespace` the stages `[pre-commit, pre-push, manual]`.
- So before this change `uv run devops ci --check --only hooks` ran three hooks, `check-added-large-files` among them. Only a `stages` line in this repository keeps that hook out of the `manual` stage.
- At a push, those three hooks ran too, before `branch-current` and with no time limit. The spec `ci-gate-rows` puts `branch-current` first in `pre-push`, and `tests/invariants/test_workflow_contracts.py` refuses a push hook with no limit. It could not see the manifest stages. With a `stages` line, the config is true to both rules.
- `check-added-large-files` reads only the files that `git diff --staged --diff-filter=A` names, so it checked nothing at a push.
- `devops ci` starts each row with an isolated environment, and `PRE_COMMIT_HOME` is not in `DEFAULT_ALLOWED_ENV_VARS` of `src/devops_cli/core/process.py`. With `PRE_COMMIT_HOME` set, `uv run devops ci --check --only hadolint` made no such directory, and a direct `pre-commit run` made it. A cache at that path would stay empty.
- `HOME` is in that list, so the row uses the default `~/.cache/pre-commit`, which `actions/cache` restores. The issue names that path.
- `uv run devops ci --check --only hooks` passed on the tracked tree with the nine stages in place, so no tracked file needs a repair.
- In a test repository, a file with no final newline made the row fail and print the diff. A file with an unused import stayed the same.
- A hygiene hook has no check-only mode: it fixes the file that it refuses. So the row changes files also with `--check`, and the help says so.

## Existing Tool Considered

pre-commit/pre-commit (MIT, maintained) runs the nine hooks in its `manual` stage with `uv run pre-commit run --all-files --hook-stage manual --show-diff-on-failure`. The change builds no hook runner and no second hook definition.

## Dependencies

- #4776: it settled the hook list and the `uv run --no-sync` entries that the manual stage runs, and `CHANGELOG.md` records its merge in 0.248.0 as `perf(ci): faster commit hooks and more fast pre-push checks`.
