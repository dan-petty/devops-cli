# Proposal: #5397

## Why
After #5346, `devops review pr` and `devops ai analyze pr` compare `<base.ref>...<head.sha>`. For a pull request merged by merge commit or fast-forward, `head` is an ancestor of `base.ref`, so the compare returns zero files and the review and analysis produce empty file lists.

## What Changes
- Add `GitHubClient.get_pull_comparison` in `src/devops_cli/github/client.py` to try `get_compare_files(base_repo, pull.base.ref, pull.head.sha)` first, and fall back to `get_pull_files(repo, number)` with `merge_base=pull.base.sha` only when `pull.merged` is true and the compare returns no files (preserving compare output for open and squash-merged PRs).
- Update `_prepare_pr_content` in `src/devops_cli/ai/review/runner.py` to use `get_pr_diff(repo, number)` when using merged-state files and `get_compare_diff` otherwise.
- Update `devops ai analyze pr` in `src/devops_cli/commands/analyze.py` to share `get_pull_comparison`.
- Add TDD tests covering merged-empty-compare review (`_prepare_pr_content`), `base.sha` contents reads, squash-merged compare preservation, open-PR compare preservation, and `devops ai analyze pr` on merged PRs.

## Capabilities
- `pr-squash-diff` (modified)

## Impact
- `src/devops_cli/github/client.py`: shared `get_pull_comparison` helper.
- `src/devops_cli/ai/review/runner.py`: `_prepare_pr_content` reads pulls files, pulls diff, and `base.sha` on merged empty compare.
- `src/devops_cli/commands/analyze.py`: `pr` command reads merged state files when compare is empty.
- `tests/support/fakes/github.py`, `tests/commands/test_review_scope.py`, `tests/commands/test_analyze.py`: tests for merged, squash-merged, and open PRs.

## Feasibility
Confirmed against `src/devops_cli/ai/review/runner.py` (line 973), `src/devops_cli/commands/analyze.py` (line 544), and `src/devops_cli/github/client.py` (`get_pull_files` at line 570, `get_pr_diff` at line 1005).

## Existing Tool Considered
`gidgethub/gidgethub` behind `GitHubSession` (`ADR 0006`) handles HTTP REST transport, pagination, and diff media-type reads through existing `get_pull_files` and `get_pr_diff`. Branching on `pull.merged and not compared.files` adds ~15 lines in project code (~80k tokens total, near-zero keep cost).
