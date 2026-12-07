# Proposal: #8895

## Why

In `src/devops_cli/roadmap/steps/cleanup.py`, `run_cleanup` reads remote heads from `origin` once (`read_remote_heads`) and later passes those tips to `_app_only` (`cleanup.py:174-204`). `_app_only` calls `foreign_commits` (`stage.py:1108`), which calls `branch_authors` (`clone_git.py:44`) to run `git fetch -q origin <branch>`. When a pull request merges and GitHub deletes its head branch (`delete_branch_on_merge: true`) between the read and the fetch, `git fetch` fails with `fatal: couldn't find remote ref` and aborts the cleanup round.

## What Changes

- Add `remote_head_exists(source, branch, operation=...)` in `src/devops_cli/roadmap/clone_git.py` using `git ls-remote --exit-code --heads origin refs/heads/<branch>` (exit `0` -> present, exit `2` -> absent, any other exit -> raises `GitOperationError`).
- In `_app_only` (`src/devops_cli/roadmap/steps/cleanup.py`), catch `GitOperationError` from `foreign_commits(source, branch)`: if `remote_head_exists(source, branch, operation=_OPERATION)` returns `False`, skip the vanished branch and continue the round; otherwise re-raise.
- Add tests in `tests/roadmap/steps/test_roadmap_step_cleanup.py` covering both a branch deleted from `origin` mid-round (round finishes `done`, logs `cleanup_round`, writes no line for the vanished branch) and a fetch failure for a branch that `origin` still holds (round fails).

## Capabilities

- `roadmap-stage/cleanup`: Skip App-only candidate branches removed from `origin` between the remote-heads read and `foreign_commits`, while failing when the remote ref still exists or `ls-remote` errors.

## Impact

- Prevents spurious `cleanup` row errors when a pull request merges concurrently with a `cleanup` round.

## Feasibility

- Checked locally: `git ls-remote --exit-code --heads origin refs/heads/main` exited `0`, and `git ls-remote --exit-code --heads origin refs/heads/no-such-branch` exited `2`.
- Confirmed `src/devops_cli/roadmap/steps/cleanup.py:198`, `stage.py:1108-1113`, and `clone_git.py:40-47` match the issue trace.

## Existing Tool Considered

Git `ls-remote --exit-code` covers missing-ref detection using standard exit code `2` without string matching git stderr messages; no external library or custom resolver is added.
