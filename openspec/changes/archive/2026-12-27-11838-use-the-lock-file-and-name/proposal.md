# Proposal: #11838

## Why

When a clone sits in the folder `repos/` of a workspace, `main_worktree_root` returns the workspace folder, not the main checkout of the clone (`src/devops_cli/core/repo.py:324-336`). That is right for workspace data, but two review callers need the main checkout of the reviewed repository and get the workspace. The mypy precondition check compares two different `uv.lock` files and ends as `coverage_gap`, and `CitedCode.project` records the workspace name instead of the reviewed repository name. Issue #11838 reports both defects.

## What Changes

- Add the public function `main_checkout_of(start_path=None)` to `src/devops_cli/core/repo.py`. It returns `_main_checkout_of(find_repo_root(start_path))`: the clone for a path in a clone under `repos/` of a workspace, and the main checkout for a path in a linked worktree. `main_worktree_root` keeps returning the workspace folder for workspace callers.
- Use `main_checkout_of` for the `uv.lock` comparison and interpreter selection in `src/devops_cli/ai/review/pipeline.py` and `src/devops_cli/security/mypy.py`, including the mypy scan fallback.
- Use `main_checkout_of(root).name` for `CitedCode.project` in `src/devops_cli/ai/review/cited_code.py`.
- Give `record_cited_code` the root of the reviewed checkout (`find_repo_root(self.target_dir)`) in `src/devops_cli/ai/review/pipeline.py`. It got `find_worktree_root(self.target_dir)`, which is the workspace for a clone under `repos/`, so a saved finding named the workspace whatever `cited_code` did.
- A review now runs mypy with the interpreter of the reviewed clone, and a saved finding in a clone or a linked worktree of it records the clone repository name. These are observable review behaviors, so the change carries a spec delta.
- Fits one pull request.

## Capabilities

### New Capabilities

- `main-checkout-root`: the public resolution of a path to the main checkout of the repository that holds it, and the unchanged workspace-root contract of `main_worktree_root`.

### Modified Capabilities

- `review-workspace`: a review compares and interprets mypy with the main checkout of the reviewed repository, and `CitedCode.project` names the repository that holds the cited file in a workspace clone and its linked worktree.

## Impact

- Source: `src/devops_cli/core/repo.py`, `src/devops_cli/ai/review/pipeline.py`, `src/devops_cli/security/mypy.py`, `src/devops_cli/ai/review/cited_code.py`.
- Tests: `tests/core/test_data_dir_worktrees.py`, `tests/security/test_review_ruff_mypy_evidence.py`, `tests/ai/review/test_cited_code.py`.
- No new dependency, setting, manifest or network egress. Other callers of `main_worktree_root` keep the workspace root.

## Feasibility

**Premise verdict:** holds

- The checkout is version 0.439.5 (`pyproject.toml:7`).
- A probe on a workspace `work` with `.git`, `AGENTS.md`, its own `uv.lock`, and a clone at `work/repos/dan-petty/devops-cli` with `[tool.mypy] python_version = "3.15"`, a different `uv.lock` and `.venv/bin/python` ran `uv run --no-sync python` against `main_worktree_root(clone)` and `_main_checkout_of(find_repo_root(clone))`. `main_worktree_root(clone).name` printed `work` and `_check_mypy_preconditions(clone, work, None)` returned `(None, ScanOutcome(status='coverage_gap', reason='worktree uv.lock hash does not match checkout; uv sync never runs on a reviewed tree'))`. The repository checkout printed `devops-cli` and `('3.15', None)`.
- In the same workspace `cited_code("pyproject.toml:1", clone / "pyproject.toml", clone).project` printed `work`, not the clone name.
- The source confirms the two callers: `src/devops_cli/ai/review/pipeline.py:2536` and `src/devops_cli/security/mypy.py:247` call `main_worktree_root`, and `src/devops_cli/ai/review/cited_code.py:47` sets `project=main_worktree_root(root).name`. `main_worktree_root` calls `_main_checkout_of(find_top_level_repo_root(start_path))` (`src/devops_cli/core/repo.py:336`), while `find_repo_root` gives the nearest checkout (`:43`). `_main_checkout_of` follows a linked worktree's `commondir` to its main checkout (`:313`).
- `src/devops_cli/security/gitleaks.py:18,321` already composes the same two steps privately for its own config lookup.

## Existing Tool Considered

The alternatives check of 2026-12-26 in #11838 records verdict `none` and no tool: this is an internal bug fix in two callers of the project's own repo-root logic. No open tool or library covers the selection of the main checkout of the repository that holds a path. The change builds instead: one small public function over two existing tested helpers (`src/devops_cli/core/repo.py:43,313`) and three call-site edits. Cost: a few hundred tokens to build, about two hundred tokens to keep and fix, and under one hour elapsed. Internal code deleted: none; the review call sites replace `main_worktree_root` with `main_checkout_of`, and the existing private helper and its callers stay.
