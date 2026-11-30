# Proposal

## Why

No CI job runs the nine commit hygiene hooks, so a tracked file with a second final newline and an agent push that used `--no-verify` reach `main` unseen (#4779). Static Analysis runs every other static row and none of these hooks.

## What Changes

- Add the `hooks` row after `hadolint` in `get_check_specs()` of `src/devops_cli/commands/ci.py`, with the command `uv run pre-commit run --all-files --hook-stage manual --show-diff-on-failure`.
- Add `hooks` after `hadolint` in `CONST_CI_CHECK_ROW_NAMES` of `src/devops_cli/config/constants.py`, so the tuple stays equal to the row table.
- Add the module map `_ROW_HELP` in `src/devops_cli/commands/ci.py` and read it in `_row_command` and `_register_row_commands`, so the help of the `hooks` row states that a local run changes files.
- Name `ci:hooks` in the `pre-commit` entry of `RUNNER_TOOLS` in `src/devops_cli/roadmap/runner_tools.py`, so the program that the new row starts has its reason.
- Give the nine hygiene hooks `stages: [pre-commit, manual]` in `.pre-commit-config.yaml`, and keep `ruff-check` and `check-added-large-files` out of the manual stage.
- Repair the one tracked file that the `hooks` row names, to end with exactly one final newline, in the group that runs the census of the tracked tree.
- Set `PRE_COMMIT_HOME` to `.data/cache/pre-commit` in the `Static Analysis Quality Gate` step of `.github/workflows/ci.yml`, and add that path to the default tooling cache paths of `.github/actions/setup-toolchain/action.yml`.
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

- Code: `src/devops_cli/commands/ci.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/runner_tools.py`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `.github/actions/setup-toolchain/action.yml`
- Documents: `docs/CLI_REFERENCE.md`, `docs/commands/ci.md`, `docs/MCP_TOOLS.md`
- Tests: `tests/commands/test_ci_row_commands.py`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`

## Feasibility

- Probe line, word for word: The path `.pre-commit-config.yaml` is a file of the staging commit. The file holds `.pre-commit-config.yaml:3:default_stages: [pre-commit]`, so a hook runs in the `manual` stage only when the hook names that stage.
- The gate table sits at `src/devops_cli/commands/ci.py:895:def get_check_specs() -> list[CheckSpec]:` and holds no `hooks` row. The tuple reads `src/devops_cli/commands/ci.py:132:CHECK_ROW_NAMES: Final[tuple[str, ...]] = CONST_CI_CHECK_ROW_NAMES`, and `src/devops_cli/config/constants.py:6224:CONST_CI_CHECK_ROW_NAMES: Final[tuple[str, ...]] = (` holds the row names with no `hooks`.
- The file names the nine hygiene hooks from `.pre-commit-config.yaml:22:- id: trailing-whitespace` through `.pre-commit-config.yaml:76:- id: ruff-format`: `trailing-whitespace`, `end-of-file-fixer`, `mixed-line-ending`, `check-yaml`, `detect-private-key`, `check-merge-conflict`, `check-toml`, `check-json` and `ruff-format`.
- `.pre-commit-config.yaml:28:- id: end-of-file-fixer` names no stage, so the hook runs in the `pre-commit` stage only today.
- `ruff-check` stays out of `manual`: `.pre-commit-config.yaml:71:entry: uv run --no-sync ruff check --config pyproject.toml --fix` rewrites a file, and the `lint` row runs the check without the fix at `src/devops_cli/commands/ci.py:911:cmd=["uv", "run", "ruff", "check", "--config", CONST_PYPROJECT_FILENAME, "."],`.
- `check-added-large-files` stays out of `manual`: `.pre-commit-config.yaml:34:- id: check-added-large-files` checks only added files under `--all-files`, and `--enforce-all` refuses the tracked `CHANGELOG.md` at 862 KB and `uv.lock` at 761 KB, as the issue gives.
- The gate already runs pre-commit through the `hadolint` row, at `src/devops_cli/commands/ci.py:1039:cmd=["uv", "run", "pre-commit", "run", "hadolint", "--all-files"],`, so the job installs the hook environments.
- Static Analysis runs every row but three: `.github/workflows/ci.yml:117:run: uv run devops ci --check --no-cache --skip test,outdated,actionlint`, so the new row joins the job with no workflow line of its own.
- The generated help hides the file changes of a local run: `src/devops_cli/commands/ci.py:3149:command.__doc__ = f"Run the {name} check."` and `src/devops_cli/commands/ci.py:3161:app.command(name=name, help=f"Run the {name} check.")(cmd)`.
- The tuple stays equal to the row table by test: `tests/commands/test_ci_row_commands.py:99:assert CHECK_ROW_NAMES == expected`.
- The tooling cache restores repo-relative paths: `.github/actions/setup-toolchain/action.yml:19:.mypy_cache` and `.github/actions/setup-toolchain/action.yml:20:.ruff_cache` are the default `tooling-cache-paths`, and `.github/workflows/ci.yml:70:cache-suffix: static` shows that the Static Analysis job takes that default list.
- The new row starts `pre-commit`: `src/devops_cli/roadmap/runner_tools.py:161:_checkout("pre-commit", "ci:hadolint", "job"),` holds no `ci:hooks`, and `tests/roadmap/test_roadmap_runner_tools.py:196:def test_a_tool_that_a_row_starts_names_that_row_as_a_reason() -> None:` fails until the entry names it. Group 1 changes both files, so the suite stays green after its step.
- The `--skip` help names every row: `src/devops_cli/commands/ci.py:1771:help=f"Skip the specified check names ({', '.join(CHECK_ROW_NAMES)}). Comma-separated or repeated.",` builds that text, `tests/ai/mcp/test_mcp_tool_listing.py:11:async def test_the_tool_listing_matches_the_snapshot(snapshot: SnapshotAssertion) -> None:` compares the tool listing with the snapshot file `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`, and `src/devops_cli/docs/generator.py:1644:results["MCP_TOOLS.md"] = self.render_mcp_tools_markdown(mcp_tools)` writes the same list into the generated document.
- The usage hint of `devops ci` reads the row names from the one constant: `src/devops_cli/core/usage_hints.py:164:from devops_cli.config.constants import CONST_CI_CHECK_ROW_NAMES`, so the new row joins that hint with no edit.
- The count of tracked files that `end-of-file-fixer` changes is unverified: no tool of this run reads the last bytes of a file, and the probes name no such path. Group 2 runs `uv run devops ci --check --only hooks` as the census of the tracked tree, repairs each file that the row names, and stops with the class `test` when the output omits one of the nine hooks or names `ruff-check` or `check-added-large-files`. The row names the repaired path at the step, and the step commits it.
- `references` for `CHECK_ROW_NAMES` listed 13 files. Six sit outside the archive: `src/devops_cli/commands/ci.py`, `src/devops_cli/config/constants.py` and `tests/commands/test_ci_row_commands.py` change in group 1, and the decision on the usage hint cites `src/devops_cli/core/usage_hints.py`, `tests/core/test_usage_hints.py` and `openspec/specs/command-telemetry/spec.md`, so each stays unchanged.
- Precondition of `uv run pre-commit run --all-files --hook-stage manual --show-diff-on-failure`: a checkout of the repository and a network, because it installs each hook environment into `PRE_COMMIT_HOME` on the first run.
- Precondition of `uv run devops ci --check --only hooks`, `uv run devops ci --check --only actionlint,zizmor`, `uv run devops ci test` and `uv run devops ci docs`: a checkout of the repository.
- The plan introduces no program: `pre-commit` and `uv` are in the runner image, and no program of this plan is `NOT_IN_RUNNER`. The pod sets `readOnlyRootFilesystem: true`, so the hook environments go to the checkout at `.data/cache/pre-commit`, which the tooling cache restores. A failed census stops the step with the class `test`, and a hook environment that fails to install stops it with the class `ci_infra`.
- First checks against the real system: `uv run devops ci test tests/commands/test_ci_row_commands.py tests/roadmap/test_roadmap_runner_tools.py`, then `uv run devops ci --check --only hooks`, then `uv run devops ci --check --only actionlint,zizmor`, then `uv run devops ci docs`, then `uv run devops ci test tests/ai/mcp/test_mcp_tool_listing.py`.
- The finding is corrected: group 5 names the file that it changes in a code span of its task, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`, and `list_files` on its folder returned that one path, so the file sits at the staging commit and the step packs it.
- The design decision on the usage hint names no source module in a bare code span. It gives a code span that holds a statement of that module at the staged commit, at `src/devops_cli/core/usage_hints.py:164:from devops_cli.config.constants import CONST_CI_CHECK_ROW_NAMES`.
- The plan cites only commands that the staged tree holds. The row name `hooks` joins `--only` in group 1, and its subcommand comes from `_register_row_commands` with no hand-written command.

## Existing Tool Considered

pre-commit/pre-commit (MIT, maintained) runs the nine hooks in its `manual` stage with `uv run pre-commit run --all-files --hook-stage manual --show-diff-on-failure`. The change builds no hook runner and no second hook definition.

## Dependencies

- #4776: it settled the hook list and the `uv run --no-sync` entries that the manual stage runs, and `CHANGELOG.md` records its merge in 0.248.0 as `perf(ci): faster commit hooks and more fast pre-push checks`.
