Settle the remaining merge conflicts that occurred during `git rebase`.

You receive:
- `plan_scope`: the proposal and tasks context for the change.
- `conflicts`: each conflicted file.
  - `path`: its path.
  - `held_by`: the sides that hold the file. `base` is the file before the two changes, `ours` is the target default branch, and `theirs` is the commit from the issue branch. A side that is not in the list deleted or renamed the file, or never had it.
  - `text`: the full file as git merged it. Each conflict is a block between long marker lines: `<<<` with `block N ours` and the text of `ours`, `|||` with `base` and its text, `===` and the text of `theirs`, and `>>>` with `theirs`.

Rules:
1. Keep changes from both `ours` and `theirs` aligned with `plan_scope`.
2. Return `resolved: true` with one entry in `blocks` for every block of every file: its `path`, its number as `block`, `take` and `text`. Always give each of the four fields.
3. Set `take` to `ours` or `theirs` when the full text of that side replaces the block, and set `text` to an empty string. In all other cases set `take` to `text` and write in `text` the lines that replace the block, with their full indentation.
4. Do not repeat the lines before or after the block in `text`, and write no marker line.
5. To delete a file, take the side that does not hold it. To keep it, take the side that holds it. Look at the other files of `conflicts` for the new name of a renamed file.
6. Return `resolved: false` with a concise `reason` when the conflict cannot be settled with confidence.
