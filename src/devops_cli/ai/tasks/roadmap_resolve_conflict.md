Settle the remaining merge conflicts that occurred during `git rebase`.

You receive:
- `plan_scope`: the proposal and tasks context for the change.
- `conflicts`: each conflicted file with its `path` and its `text`. The text is the full file as git merged it. Each conflict is a block:
  - a line of 32 `<` characters with `block N ours`, then the text of the target default branch
  - a line of 32 `|` characters with `base`, then the text before the two changes
  - a line of 32 `=` characters, then the text of the commit from the issue branch
  - a line of 32 `>` characters with `theirs`
- `deleted_by` of a file: the side that deleted the file, `ours` or `theirs`, or null.

Rules:
1. Keep changes from both `ours` and `theirs` aligned with `plan_scope`.
2. Return `resolved: true` with one entry in `blocks` for every block of every file: its `path`, its number as `block`, and the `text` that replaces the block.
3. Write in `text` only the lines that replace the block, with their full indentation. Do not repeat the lines before or after the block, and write no marker line.
4. Use an empty `text` when no line stays. An empty text for the full content of a file that one side deleted deletes the file.
5. Return `resolved: false` with a concise `reason` when the conflict cannot be settled with confidence.
