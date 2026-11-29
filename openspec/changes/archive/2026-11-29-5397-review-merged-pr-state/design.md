# Design

## Decisions
- **Compare first; fall back to pulls endpoints only when `pull.merged` and compare is empty**: Open and squash-merged pull requests retain files in `compare/{base.ref}...{head.sha}` and must stay on the compare output so stale `pulls/{number}/files` lists are not used. Only merge-commit and fast-forward merged pull requests yield an empty compare while `pull.merged` is true; those read `pulls/{number}/files?per_page=100`, `pulls/{number}` in diff media type, and `base.sha` for base file content.
- **Share the selection helper in `GitHubClient.get_pull_comparison`**: Both `devops review pr` and `devops ai analyze pr` call one helper returning `(CompareFiles, from_merged_state)` so truncation and fallback behavior stay identical without duplication.

## Rejected alternatives
- **Use pulls files for every merged PR**: Rejected because squash-merged PRs retain stale pre-merge file lists at `pulls/{number}/files` when `base` moved (#5346).
- **Diff `merge_commit_sha^1...merge_commit_sha`**: Rejected because fast-forward merges leave `merge_commit_sha == head.sha` and lose earlier PR commits.
