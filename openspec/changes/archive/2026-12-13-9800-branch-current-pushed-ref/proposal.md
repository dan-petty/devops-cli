# Proposal: #9800

## Why

#9800: the pre-push hook `branch-current` tests `${PRE_COMMIT_TO_REF:-HEAD}`. pre-commit sets no `PRE_COMMIT_TO_REF` for the first push of a whole history to a remote that holds no ref. It sets only `PRE_COMMIT_LOCAL_BRANCH`, the pushed ref. A push can send any ref from any checkout, so the hook can test another ref than the one that the push sends. #9791 fixed the same fault in `commitizen-branch`, and the reviews of #9776 and #9795 found it in this hook.

## What Changes

- `.pre-commit-config.yaml`: the hook tests the pushed commit (`PRE_COMMIT_TO_REF`) if set, else the pushed ref (`PRE_COMMIT_LOCAL_BRANCH`), else `HEAD`. This is the rule of `commitizen-branch`. The entry is `git merge-base --is-ancestor FETCH_HEAD "${PRE_COMMIT_TO_REF:-${PRE_COMMIT_LOCAL_BRANCH:-HEAD}}"`.
- `.pre-commit-config.yaml`: the comment of the hook names the rule and the reason.
- `tests/git/test_branch_current_hook.py` and `tests/support/branch_current_hook.py`: five tests for the rule. The support module sets `PRE_COMMIT_TO_REF` and `PRE_COMMIT_LOCAL_BRANCH` as pre-commit sets them, or leaves them unset.
- `openspec/specs/pre-push-branch-current/spec.md`: a new requirement names the three rungs of the rule, with four scenarios.
- The change makes no change to the limit of any hook. The fetch limit of 24 s and its line stay as they are.
- A push of a tag, a push that deletes a ref and a push with no new commit behave as before.
- The change fits one pull request.
- The change alters what a person sees at a push, so it carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pre-push-branch-current`: a new requirement, "The hook tests the pushed commit, else the pushed ref, else HEAD". The existing requirements stay true as written.

## Impact

- Each `git push` of this repository runs the new entry. The test of a normal push does not change: pre-commit sets `PRE_COMMIT_TO_REF` for it.
- The first push of a ref tests the pushed ref, and not `HEAD`. A pushed ref that is behind `origin/main` now fails the hook, and a current ref passes from a `HEAD` that is behind.
- A push that deletes a ref runs no hook, as before. A push with no new commit ends with `Everything up-to-date`.

## Feasibility

Read and run on 2026-12-13 (pre-commit 4.7.0, git 2.55.0):

- `_pre_push_ns` of `pre_commit/commands/hook_impl.py` (line 120) passes `from_ref` and `to_ref` when the remote knows the old tip, or when the new commits have a base. For the whole tree with its root commit (line 157), it passes `all_files=True` and no `to_ref`. In each case it passes `local_branch` and `remote_branch`.
- `pre_commit/commands/run.py` sets `PRE_COMMIT_TO_REF` only with `from_ref` (line 392). It sets `PRE_COMMIT_LOCAL_BRANCH` and `PRE_COMMIT_REMOTE_BRANCH` for each push (line 402).
- Real pushes to empty bare remotes, with the hook installed by `pre-commit install --hook-type pre-push` in a throwaway repository, and the `branch-current` block of `origin/main`. A hook that prints the `PRE_COMMIT_` variables shows `PRE_COMMIT_LOCAL_BRANCH`, `PRE_COMMIT_REMOTE_BRANCH`, `PRE_COMMIT_REMOTE_NAME` and `PRE_COMMIT_REMOTE_URL`, and no `PRE_COMMIT_TO_REF`.
  - Case (a): `HEAD` holds `origin/main` and the pushed ref `stale` does not. The entry of `origin/main` passes, and `stale` reaches the remote. The new entry fails and names `git fetch origin && git rebase origin/main`. The push stops.
  - Case (b): `HEAD` is behind `origin/main` and the pushed ref `current` holds it. The entry of `origin/main` fails with the same line, and the push stops. The new entry passes, and `current` reaches the remote.
  - A tag push, a push with no new commit and a delete give the same result with both entries.
- The five new tests run the entry with the variables as pre-commit sets them. Two fail on the entry of `origin/main`, the two first-push cases. Three pass on both, and fix the rule for the pushed commit and for `HEAD`.

## Existing Tool Considered

pre-commit sets `PRE_COMMIT_LOCAL_BRANCH` itself, and `git merge-base --is-ancestor` takes any revision, so the change adds no tool. It edits the one local hook of #4670. The cost to build is about 25 thousand tokens and 1 hour, with the proof pushes. The change deletes the `HEAD`-only test of the hook.
