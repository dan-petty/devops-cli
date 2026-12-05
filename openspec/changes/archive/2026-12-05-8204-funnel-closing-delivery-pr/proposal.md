# Proposal: #8204

## Why
`devops roadmap eval funnel` currently picks an item's delivery pull request by calling `_pick_delivery_pull` across all same-repo cross-referenced pull requests with `PullKind.DELIVERY`, taking the merged pull request with the latest `created_at`. A later release pull request (`chore(main): release ...`) or an unrelated merged pull request that merely names `#<item>` replaces the pull request that actually closed the item, distorting `ready delivery PR to merge` and `path`.

## What Changes
- Extend `_SEARCH_QUERY` and `_IssueNode` in `src/devops_cli/roadmap/job_funnel.py` to read `closedByPullRequestsReferences` (`first: _SEARCH_PAGE_SIZE`) on each issue node in the GraphQL window search.
- Add `closing_pulls: Collection[int] | None = None` to `parse_issue_timeline` and filter delivery candidates to `p.number in closing_pulls` when `closing_pulls is not None`; pass closing pull request numbers from `read_repo_funnel_items`.
- Add unit tests in `tests/roadmap/test_job_funnel.py` (and `closing_pulls` support to `issue_node` in `tests/support/roadmap_funnel.py`) covering closing PR selection among multiple merged PRs, zero closing PRs giving `delivery_pr=None`, G1 funnel reporting, and `read_repo_funnel_items` GraphQL query inspection.

## Capabilities
- `roadmap-eval-funnel`: Restrict delivery pull request selection in `parse_issue_timeline` and `read_repo_funnel_items` using `Issue.closedByPullRequestsReferences`.

## Impact
- `src/devops_cli/roadmap/job_funnel.py`
- `tests/support/roadmap_funnel.py`
- `tests/roadmap/test_job_funnel.py`

## Feasibility
Confirmed in `src/devops_cli/roadmap/job_funnel.py` (`_pick_delivery_pull`, `parse_issue_timeline`, `_SEARCH_QUERY`, `read_repo_funnel_items`) and verified against the GitHub GraphQL schema (`Issue.closedByPullRequestsReferences` returns merged and open closing PRs with `first: 100`).

## Existing Tool Considered
No open external library picks an item's closing delivery pull request for `devops roadmap eval funnel`. Reuses GitHub GraphQL `Issue.closedByPullRequestsReferences` via the existing window search in `job_funnel.py`.
