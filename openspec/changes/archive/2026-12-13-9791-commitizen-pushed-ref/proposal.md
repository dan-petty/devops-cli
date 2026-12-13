# Proposal: #9791

## Why

#9791: the pre-push hook `commitizen-branch` takes `HEAD` as the pushed ref when pre-commit sets no `PRE_COMMIT_TO_REF`. A push can send any ref from any checkout, so the hook can check another ref than the one that the push sends. The hook came with #9774. Two independent reviews of #9776 found this gap and the gaps of the documents and the comments after the merge. The list is in What Changes.

## What Changes

The reviews of #9776 found these gaps, and the change closes each of them:

- A first push of a ref with a bad commit message passes the hook when `HEAD` is clean.
- A first push of a clean ref fails the hook when `HEAD` holds a bad message. An example is the seed push of `refs/remotes/origin/main` from a clone that sits on another branch.
- A `cz` that `timeout` ends gives the exit code 124 and no text, because coreutils `timeout` prints nothing.
- `docs/SDLC.md` says that `ruff-check` stays out of the `manual` stage, but the hook runs there.
- `CONTRIBUTING.md` and `docs/SDLC.md` say that the `pre-push` hooks run on the files of the push. For the first push of a whole history, pre-commit runs them on all files.
- The comments of the two commitizen blocks of `.pre-commit-config.yaml` sit above the wrong hook and copy numbers of other limits.
- The design of #9774 does not record why the hook is local and does not override the `entry` of the upstream hook.

The edits:

- `.pre-commit-config.yaml`: the range of `commitizen-branch` is `origin/main..${PRE_COMMIT_TO_REF:-${PRE_COMMIT_LOCAL_BRANCH:-HEAD}}`. It ends at the pushed commit if set, else at the pushed ref, else at `HEAD`.
- `.pre-commit-config.yaml`: the entry prints one line for the exit code 124 of `timeout`, and then returns the code. The exit code 3 still passes, and every other code still fails.
- `.pre-commit-config.yaml`: each comment of the commitizen blocks sits above the hook that it describes. The comments copy no limit of another hook, and name the test that owns the time budget.
- `tests/git/test_commitizen_branch_hook.py` and `tests/support/commitizen_branch_hook.py`: three tests for the range rule and one for the line of the code 124. The support module sets the two variables as pre-commit sets them.
- `CONTRIBUTING.md` and `docs/SDLC.md`: `ruff-check` runs in the `manual` stage, and the first push of a whole history runs the `pre-push` hooks on all files.
- The change makes no change to the limit of any hook. The limits stay as #9774 set them.
- The change fits one pull request.
- The change alters what a person sees at a push, so it carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `commit-message-form`: the requirement "The branch hook handles a push with no range" takes the pushed ref, and the line for the code 124.

## Impact

- Each `git push` of this repository runs the new entry. The check of a normal push does not change: pre-commit sets `PRE_COMMIT_TO_REF` for it.
- A first push of a ref checks the commits that the pushed ref adds past `origin/main`, and not the commits of `HEAD`.
- A push that deletes a ref runs no hook, as before.

## Feasibility

Read on 2026-12-13 (commitizen 4.20.1, pre-commit 4.7.0, git 2.55.0):

- `_pre_push_ns` of `pre_commit/commands/hook_impl.py` passes `local_branch` for each push and `from_ref` and `to_ref` only when it has a base. For the whole tree with its root commit, it passes `all_files=True` and no `to_ref`.
- `pre_commit/commands/run.py` sets `PRE_COMMIT_LOCAL_BRANCH` and `PRE_COMMIT_REMOTE_BRANCH` when the four push values are set, and `PRE_COMMIT_TO_REF` only with `from_ref`.
- `_pre_push_ns` skips each line of a push whose local object name is all zeros, so a delete runs no hook.
- Real pushes to empty bare remotes, with the hook installed by `pre-commit install --hook-type pre-push`:
  - A first push of a ref with `bad message`, from a clean `HEAD`: the entry of `origin/main` passes, and the new entry fails and names the commit.
  - A first push of a clean ref, from a `HEAD` with `bad message`: the entry of `origin/main` fails, and the new entry passes.
  - The seed push of `refs/remotes/origin/main` from a bad branch: the entry of `origin/main` fails, and the new entry passes.
  - Four cases give the same result with both entries:
    - A first push of a whole history.
    - A clean push to a remote with `main`.
    - A bad commit onto a known remote tip.
    - A delete.
  - With a `timeout` stub that exits 124, the old entry fails with no line, and the new entry fails with one line.
- The new tests fail on the entry of `origin/main` in three cases. These are a bad pushed ref, a clean pushed ref with a bad `HEAD`, and the line for the code 124.
- `ruff-check` over all files runs in the first push of a whole history, in the `manual` stage and in `make lint`. The design gives the measured times.

## Existing Tool Considered

pre-commit sets `PRE_COMMIT_LOCAL_BRANCH` itself, and `cz check` takes a range, so the change adds no tool. It edits the one local hook that #9774 wrote. A hook of the commitizen repository could set the same entry through an override of `entry`. The design records why the change keeps the local hook.

The cost to build is about 40 thousand tokens and 2 hours, with the proof pushes. The change deletes the `HEAD`-only range and the comment text that copies other limits. It also deletes the wrong statement of `docs/SDLC.md` on the `manual` stage.
