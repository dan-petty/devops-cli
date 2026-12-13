# Proposal: #9774

## Why

#9774: the pre-push hook `commitizen-branch` fails on the first push of a whole history to a remote that holds no ref, such as the seed of a new Gitea repository (`git push gitea main:refs/heads/main`). The failure blocks the seed of devops-cli on Gitea. The owner decided on 2026-12-13 that hooks run on every git push, so a skip of the hook is not an option.

## What Changes

- `.pre-commit-config.yaml`: `commitizen-branch` is a local hook. Its entry runs `cz check --message-length-limit 72` on the range `origin/main..${PRE_COMMIT_TO_REF:-HEAD}`. An unset `PRE_COMMIT_TO_REF` means `HEAD`. The exit code 3 of `cz check` (`No commit found with range`) passes, because a range with no commit has nothing to check. Every other exit code of `cz check` fails the hook. The entry runs `cz` under `timeout 6`, so a `cz` that hangs ends with the exit code 124 and fails the hook. The hook `commitizen` of the commitizen repository stays as it is.
- `.pre-commit-config.yaml`: the limit of `ruff-check` goes from 10 s to 4 s. The local hook is counted as a `pre-push` hook, which the upstream hook was not, and it needs a limit. The sum of the limits stays at 94 s. The owner chose this change of one limit in the session of 2026-12-13.
- `tests/git/test_commitizen_branch_hook.py` and `tests/support/commitizen_branch_hook.py`: the tests run the entry of the hook in a real repository with a bare `origin`, and one test shows that the exit code 124 of `timeout` fails the hook.
- `CONTRIBUTING.md`: the text of the hook says that a push with no new commit passes.
- `docs/SDLC.md`: the range of the limits of the hooks of the `pre-push` stage is 4 s to 10 s.
- The change fits one pull request.
- The change alters what a person sees at a push, so it carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `commit-message-form`: the requirement "The git hooks check each commit message" names `commitizen-branch` as a local hook; a new requirement holds the scenarios of the unset range and of the exit codes.

## Impact

- Each `git push` of this repository runs the new entry. `uv run --no-sync` starts `cz` from the environment of the repository, as the hooks `ruff-check` and `mypy` do.
- A push to a remote with no ref passes the hook when `HEAD` adds no commit past `origin/main`, and checks each commit that it adds.

## Feasibility

Read on 2026-12-13 (commitizen 4.20.1, pre-commit 4.7.0):

- pre-commit sets no `PRE_COMMIT_TO_REF` when a push sends the whole tree with its root commit: `_pre_push_ns` of `pre_commit/commands/hook_impl.py` (line 153) returns `all_files=True` with no `from_ref` and no `to_ref`.
- `os.path.expandvars` of `commitizen/commands/check.py` (line 48) leaves `$PRE_COMMIT_TO_REF` as text when the variable is unset, and does not read the form `${VAR:-HEAD}`.
- `cz check --rev-range 'origin/main..$PRE_COMMIT_TO_REF'` with the variable unset exits 23: `fatal: ambiguous argument 'origin/main..$PRE_COMMIT_TO_REF': unknown revision`.
- `cz check --rev-range origin/main..HEAD` with no commit past `origin/main` exits 3: `No commit found with range: 'origin/main..HEAD'`. With the commit `bad message` past `origin/main` it exits 14 and names the commit. An unknown revision exits 23.
- The new tests fail on the old form of the hook: the case of the unset range fails with the 23 error, and the case of the unset range with a bad commit on `HEAD` does not name the commit. With a hook that sets `HEAD` but does not pass the exit code 3, the case of the unset range with no new commit fails.

## Existing Tool Considered

The commitizen hook `commitizen-branch` (v4.20.1) covers the check, but its range comes from `args`, which pre-commit passes with no shell, and commitizen expands only `$VAR`. The tool has no option for an unset variable, so the change keeps `cz check` and the commitizen hook `commitizen`, and writes only the entry of one local hook. The cost to build is about 30 thousand tokens and 1 hour. The change deletes the `commitizen-branch` entry of the commitizen repository in `.pre-commit-config.yaml`.
