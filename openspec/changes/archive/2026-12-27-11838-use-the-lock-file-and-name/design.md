# Design

## Context

See `proposal.md` - Why. `find_repo_root` returns the nearest folder holding `.git` or `pyproject.toml`, so a clone under `repos/` and a linked worktree of that clone each resolve to their own checkout (`src/devops_cli/core/repo.py:43-58`). `_main_checkout_of` takes that checkout root and returns the main checkout when the root is a linked worktree, following `.git` and `commondir`; otherwise it returns the root itself (`src/devops_cli/core/repo.py:313-321`). `main_worktree_root` instead starts from `find_top_level_repo_root`, which deliberately climbs from a nested clone to its workspace (`src/devops_cli/core/repo.py:234-249,324-336`).

The two review callers use `main_worktree_root`: the pipeline sets `checkout_root = main_worktree_root(self.target_dir)` (`src/devops_cli/ai/review/pipeline.py:2536`), the mypy scan fallback sets `effective_checkout = main_worktree_root(tree)` (`src/devops_cli/security/mypy.py:247`), and cited code sets `project=main_worktree_root(root).name` (`src/devops_cli/ai/review/cited_code.py:47`). The probe in the proposal shows the workspace name and a `coverage_gap` for a workspace clone, against the clone name and `('3.15', None)` for `_main_checkout_of(find_repo_root(clone))`.

## Goals / Non-Goals

**Goals:**

- Resolve a path to the main checkout of the repository that holds it, as one public function in `devops_cli.core.repo`.
- Use that main checkout for the mypy lock comparison, interpreter selection and `CitedCode.project`.
- Keep `main_worktree_root` and its workspace callers unchanged.

**Non-Goals:**

- Change `main_worktree_root`, `find_top_level_repo_root`, `find_repo_root` or `_main_checkout_of`.
- Change the cited-code record format, mypy cache key, lock-hash rule or review report.
- Change the private composition in `src/devops_cli/security/gitleaks.py:321`.

## Decisions

### D1: Add `main_checkout_of(start_path=None)` as a thin public composition

Add to `src/devops_cli/core/repo.py`:

```python
def main_checkout_of(start_path: Path | str | None = None) -> Path:
    return _main_checkout_of(find_repo_root(start_path))
```

The argument type matches `find_repo_root` and `main_worktree_root` (`src/devops_cli/core/repo.py:43,324`): a path, a string, a file path or nothing. `find_repo_root` resolves the path and steps up from a file to its folder (`:49-53`), so each caller can pass its `target_dir`, reviewed tree or checkout root unchanged. `_main_checkout_of` accepts that resolved root (`:313`).

For a path inside a clone under `repos/` of a workspace, `find_repo_root` returns the clone, whose `.git` is a directory, so `_main_checkout_of` returns the clone. For a path inside a linked worktree of that clone, `find_repo_root` returns the worktree, whose `.git` file and `commondir` lead `_main_checkout_of` to the clone. For a checkout that holds no repository, `find_repo_root` returns the given folder (`:58`), so `main_checkout_of` returns that folder, as the current `cited_code` behavior does for a plain test folder.

### D2: Update the four review call sites and no workspace caller

- `src/devops_cli/ai/review/pipeline.py:2522,2536`: import `main_checkout_of` and set `checkout_root = main_checkout_of(self.target_dir) if self.target_dir else None`.
- `src/devops_cli/security/mypy.py:26,247`: import `main_checkout_of` in place of `main_worktree_root` and set `effective_checkout = checkout_root if checkout_root is not None else main_checkout_of(tree)`. Update the `run_mypy_scan` docstring sentence that names the fallback.
- `src/devops_cli/ai/review/cited_code.py:21,47`: import `main_checkout_of` and set `project=main_checkout_of(root).name`. Update the `cited_code` docstring sentence about the project name.
- `src/devops_cli/ai/review/pipeline.py`, `generate_consolidated_report`: pass `find_repo_root(self.target_dir)` to `record_cited_code` in place of `find_worktree_root(self.target_dir)`. The second function gives the workspace for a clone under `repos/` by design, so `main_checkout_of` would start at the workspace. `_resolve_file_path` of the same class already uses `find_repo_root`.

`main_worktree_root` stays as it is, because the callers that need the workspace still call it: `src/devops_cli/infra/onboard.py:101`, `src/devops_cli/ai/model_bundler.py:43`, `src/devops_cli/sandbox/logs.py:106`, `src/devops_cli/core/repo.py:559,575`, `src/devops_cli/server/routes/workspace.py:85`, `src/devops_cli/commands/devcontainer.py:1268,1803,1838` and `src/devops_cli/core/cleanup.py:260`.

### D3: Pin the behavior in existing behavior test files

- `tests/core/test_data_dir_worktrees.py` already builds a workspace, a `repos/` clone and its linked worktree with `.git` files and no real git process (`tests/core/test_data_dir_worktrees.py:54-75,178-197,280-299`). Add `main_checkout_of` there next to the `main_worktree_root` workspace test.
- `tests/security/test_review_ruff_mypy_evidence.py` already runs `ReviewPipelineOrchestrator._run_review_evidence` and `run_mypy_scan` over temporary trees (`:375-391,513-551`). Add the workspace clone cases there, using `scanner_fake` and `tool_executor_fake` to read the mypy request program.
- `tests/ai/review/test_cited_code.py` already saves a review through `ReviewPipelineOrchestrator`. Add the workspace clone and linked worktree cases there, through the orchestrator, because a direct call of `record_cited_code` does not show which root the pipeline gives.

No document describes this root choice for review, so no document changes.

## Rejected alternatives

- **Change `main_worktree_root` to return the main checkout of the repository.** Workspace callers rely on the workspace folder: `src/devops_cli/server/routes/workspace.py:85` comments that the gitignored `repos/` exists only in the main checkout, `src/devops_cli/core/repo.py:559` resolves relative data under it, and `src/devops_cli/commands/devcontainer.py:1803` uses it for backup folders. Changing it would break workspace data and discovery.
- **Rename `_main_checkout_of` public and make each caller call `find_repo_root` first.** The private helper has existing callers inside `core/repo.py` (`:336,380`) and `src/devops_cli/security/gitleaks.py:18,321`; renaming it changes those contracts, and each caller would repeat the two-step composition that `main_checkout_of` expresses once.
- **Resolve the checkout only when `main_worktree_root(path)` differs from `find_repo_root(path)`.** This adds a branch and two sources of the checkout in each call path. `main_checkout_of` gives one rule for a workspace clone, a linked worktree and a standalone checkout, so the pipeline, mypy fallback and cited code cannot diverge.
- **Use `find_repo_root(root).name` for `CitedCode.project` without the main checkout.** For a linked worktree, `find_repo_root` returns the worktree folder itself (`src/devops_cli/core/repo.py:43-58`), whose folder name is the worktree name and not the clone repository name. The issue acceptance requires the clone name for a finding in a linked worktree.
- **Add a workspace-specific lookup for `repos/` clones.** `_main_checkout_of(find_repo_root(path))` already gives the clone for both a clone and its linked worktree, and the same composition is in use at `src/devops_cli/security/gitleaks.py:321`; a second path rule duplicates workspace layout knowledge in the review modules.

## Risks / Trade-offs

- `CitedCode.project` for a plain test folder with `pyproject.toml` and no `.git` stays the folder name: `find_repo_root` returns that folder and `_main_checkout_of` returns its argument (`src/devops_cli/core/repo.py:58,313-321`).
- A stale linked worktree whose git directory was pruned still resolves through `_stale_worktree_common_dir` inside `_main_checkout_of` (`src/devops_cli/core/repo.py:112-123,316`), so the change keeps the existing stale-worktree behavior.
- The mypy fallback now resolves the repository checkout on every scan that passes no `checkout_root`; the path work is file reads and no subprocess, as `find_repo_root` and `_main_checkout_of` use the filesystem.

## Open Questions

None.
