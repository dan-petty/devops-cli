# Proposal: Worktree prune treats the rumdl cache as regenerable

## Why

Issue #9301. `devops repos worktrees prune` keeps a worktree that holds ignored data files. The hook `rumdl-check` writes the cache folder `.rumdl_cache/` in each checkout where it runs. `CONST_WORKTREE_REGENERABLE_PATHSPECS` (`src/devops_cli/config/constants.py:810-831`) does not list the folder. Thus `ignored_data_files` (`src/devops_cli/git/worktree_inventory.py:246-279`) counts its files as data, and the scope rule keeps the worktree.

On 2026-12-10 the disk of the devcontainer was full. The prune preview refused all 274 worktrees, and 161 refusals named a file of this cache first.

## What Changes

- `CONST_WORKTREE_REGENERABLE_PATHSPECS` excludes `.rumdl_cache` at any depth, as it excludes `.ruff_cache` and `.mypy_cache`.
- `devops repos worktrees prune` and the reclaim of `devops repos worktrees add` then remove a clean worktree of a merged pull request whose only ignored files are in `.rumdl_cache/`. Both commands read the same scope rule (`scope_refusal`).
- The requirement "Regenerable paths hold no data" of `repos-worktrees-prune` names `.rumdl_cache` and gains a scenario.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repos-worktrees-prune`: the rumdl cache is a regenerable path.

## Impact

- `src/devops_cli/config/constants.py`: one pathspec.
- `tests/git/test_repos_worktrees_reclaim_scope.py`: one new test with two cases, for a cache at the root and in `docs/adr/`. The test of a worktree that holds data gets one more case.
- No command, option or output format changes. The help texts of the two commands name the caches only by example ("such as .venv"). Thus they stay correct, and the generated pages do not change.
- The change fits one pull request.

## Feasibility

Confirmed on main at `be4932a81` (version 0.324.1):

- `CONST_WORKTREE_REGENERABLE_PATHSPECS` holds 20 pathspecs, and none names `.rumdl_cache`.
- `.pre-commit-config.yaml:76-99` runs two hooks of `rvben/rumdl-pre-commit`: `rumdl-check` for the Markdown files, and a second `rumdl-check` for the ADR template headings in `docs/adr/`. A run writes `.rumdl_cache/<version>/<hash>.json` and `.rumdl_cache/workspace_index.bin` in the checkout. On 2026-12-10 the main checkout also held `docs/adr/.rumdl_cache/`. The `.rumdl_cache/.gitignore` that rumdl writes starts with "# Automatically created by rumdl." and holds `*`. Thus git hides the folder, and `git ls-files --others --ignored --exclude-standard` lists its files. rumdl 0.3.11 also writes `.rumdl_cache/CACHEDIR.TAG`.
- On 2026-12-10, `uv run devops repos worktrees prune --json` refused all 274 worktrees. 170 refusals named ignored data files. In 161 of them, the first file was in `.rumdl_cache/`, for example "holds 723 ignored data files: .rumdl_cache/.gitignore, ...". An agent then deleted the 167 `.rumdl_cache` folders of the managed folder. After that, the same command with `--confirm` removed 93 worktrees of merged pull requests and 132,033,604,175 bytes.

## Existing Tool Considered

git hides the cache through the `.gitignore` that rumdl writes. The fix uses the pathspec magic `:(exclude,glob)` of git, which the tuple already uses for the other caches. The design compares two other tools: the cache-directory option of rumdl and the Cache Directory Tagging Specification (`CACHEDIR.TAG`). The written cost of the change is about 1,500 tokens and 30 minutes.

The change deletes no internal code.
