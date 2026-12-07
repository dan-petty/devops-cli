# Design

## Decisions

- Add `remote_head_exists(source: Path, branch: str, *, operation: str) -> bool` in `src/devops_cli/roadmap/clone_git.py`, calling `git ls-remote --exit-code --heads origin refs/heads/<branch>`.
  - Exit status `0`: returns `True`.
  - Exit status `2`: returns `False` (the branch no longer exists on `origin`).
  - Any other exit status: raises `GitOperationError` so transport or auth failures do not mask missing-ref checks.
- Guard `foreign_commits(source, branch)` in `_app_only` (`src/devops_cli/roadmap/steps/cleanup.py`): when `GitOperationError` occurs, call `remote_head_exists`; if `False`, `continue`; if `True`, re-raise the original `GitOperationError`.

## Rejected alternatives

- Matching `"couldn't find remote ref"` text in git stderr: fragile across git locales/versions.
- Changing `branch_authors` (`clone_git.py:40-47`) to fetch-prune or ignore missing branches: `stage` also uses `branch_authors` and expects a missing branch check there to stay an error.
