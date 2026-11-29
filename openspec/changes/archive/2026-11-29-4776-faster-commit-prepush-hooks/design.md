# Design

## Decisions
- **Replace `ruff-pre-commit` with local `uv run --no-sync ruff` hooks**: Keeps `uv.lock` as the single source of truth for Ruff's version while keeping `--config pyproject.toml --fix` enforced by `tests/commands/test_ruff_complexity_cap.py`.
- **Stage-scope `ast-grep-scan` and rule-scope `ast-grep-test` with `--no-sync`**: `ast-grep-scan` targets `files: ^(src|tests)/` and `types: [python]` without `pass_filenames: false` so commits scan only staged Python files; `ast-grep-test` targets `files: ^(\.ast-grep/|sgconfig\.yml$)` so rule tests run only when rules or rule config change. Both run `uv run --no-sync`.
- **Keep plain `uv run` with `timeout 90` on `openspec-gate`**: Worktrees without a local synced venv rely on `uv run devops ...`, and `devops ci` has no `--timeout` option (`tests/invariants/test_workflow_contracts.py`).
- **Keep `devops-ci-pre-push` at `timeout 40` and `devops-ci-workflows-pre-push` at `timeout 30` with `branch-current` (`timeout 24`) first**: Preserves the 94 s total (`94 + 25 = 119 < 120` in `tests/invariants/test_workflow_contracts.py:218-239`) while running `lint,format,constructs,swallowed-failures,deps,uv-check,domain`.
- **Remove `"constructs"` from `CONST_ROADMAP_IMPLEMENT_SCOPED_ROWS`**: `run_scoped_checks` already runs the `pre-push` hook stage (`timeout 40 ... constructs ...`), so running `constructs` again in `static` (`docs,openspec`) duplicates work.
- **Keep `pre-commit-hooks` at `v6.0.0`, use `language: unsupported`, set `minimum_pre_commit_version: 4.4.0`, and strip redundant `stages: [pre-commit]`**: Pre-commit 4.7.0 is installed (`pre-commit --version`) and `default_stages: [pre-commit]` already covers every commit hook.

## Rejected alternatives
- **Keep `ruff-pre-commit` mirror (`rev: v0.17.6`)**: Rejected because dual Ruff pins drifted between `.pre-commit-config.yaml` and `uv.lock` (see #4776 problem statement).
- **Use `--timeout 60` or `--timeout 90` flags on `devops ci`**: Rejected because `devops ci` has no `--timeout` flag and raising `devops-ci-pre-push` above `40 s` would exceed the 120 s shell budget (`tests/invariants/test_workflow_contracts.py:218-239`).
- **Keep `"constructs"` in `CONST_ROADMAP_IMPLEMENT_SCOPED_ROWS` (`src/devops_cli/config/constants.py:4078`)**: Rejected because the pre-push stage of the runner Job runs `constructs`, so keeping it runs full ast-grep twice per push.
- **Leave `language: system` and redundant `stages: [pre-commit]`**: Rejected because `pre-commit` 4.4.0 replaced `system` with `unsupported` and `default_stages: [pre-commit]` makes per-hook `stages: [pre-commit]` redundant.
