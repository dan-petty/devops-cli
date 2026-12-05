Settle the remaining merge conflicts that occurred during `git rebase`.

You receive:
- `plan_scope`: the proposal and tasks context for the change.
- `conflicts`: each conflicted file path with `base` (index stage 1), `ours` (the target default branch side, index stage 2), and `theirs` (the branch commit being rebased, index stage 3). Note that during `git rebase`, `ours` is the target branch (`onto`) and `theirs` is the commit from the issue branch.

Rules:
1. Keep changes from both `ours` and `theirs` aligned with `plan_scope`.
2. Return `resolved: true` with an entry in `files` for every path in `conflicts`, holding the complete file text with no conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`), or `content: null` if the file must be deleted.
3. Do not include any file path outside `conflicts`.
4. Return `resolved: false` with a concise `reason` when the conflict cannot be settled with confidence.
