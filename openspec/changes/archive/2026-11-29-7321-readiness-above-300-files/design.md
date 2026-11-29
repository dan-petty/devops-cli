# Design

## Decisions
- Keep GitHub `compare/{base}...{head}` as the primary read so readiness still gets GitHub's `merge_base_commit.sha`.
- When `compared.truncated` is true, complete `CompareFiles` via `complete_compare_files` using `list_changed_files(root, compared.merge_base, head)`. A non-empty local diff replaces `files` and sets `truncated=False`; an empty or failed local diff leaves `compared` (`truncated=True`) intact so partial lists never produce a false missing-archive blocker.
- Translate `ChangedFile.change_type == "deleted"` to `CONST_PR_FILE_REMOVED_STATUS` (`removed`) and keep `old_path` in `previous_filename` so grounding and archive rules match GitHub payloads.
- Share `complete_compare_files` between `read_changed_files` (`merge_readiness.py`) and `read_draft` (`implement_pull.py`) so both `devops pr check-readiness` and `devops pr ready` evaluate PRs with more than 300 changed files consistently.

## Rejected alternatives
- Paging `/pulls/{number}/files`: uses the PR's original base SHA when a merge commit moves the merge base (#2530), which violates the `No pulls files request` requirement.
- Treating 300-file compare results as complete: drops files beyond index 299 and triggers false missing change-folder blockers.
