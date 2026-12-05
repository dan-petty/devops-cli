# Design: Close Empty Template Pull Requests in Row 9 (#7888)

## Context

Row 9 (`template_row` in `src/devops_cli/github/onboard/template_pr.py`) owns the `ci/repository-template` branch and its draft pull request. Previously:
- When `not missing` and `not changes`, row 9 returned `RowState.PRESENT` while leaving an already-empty open template PR open.
- When `not missing` and `changes` repaired the branch (`_push_files(..., missing=[], ...)`), row 9 committed the default head tree on `ci/repository-template`, left the PR open, and row 11 returned `RowState.SKIPPED` ("adds no file"). On the next run, both rows returned `RowState.PRESENT` with the empty PR still open.

## Decisions

1. **Close in Row 9 via `ROUTES`**: Register `Route("template-pull-close", 9, "PATCH", "/repos/{repo}/pulls/{pull}", RouteOwner.TEMPLATE_PULL, "close empty template pull request")` in `src/devops_cli/github/onboard/routes.py`.
2. **Plan vs Confirm**:
   - Notice `writer.rest("template-pull-close", f"/repos/{repo}/pulls/{number}", {"state": "closed"})` naturally records the planned write during `--plan` and executes the `PATCH` during `--confirm`.
   - When an open template PR has the default branch tree already (`not missing and not changes`), or after row 9 repairs the branch to have the default branch tree (`not missing and changes` -> `_push_files` writes default tree on `--confirm`), the PR head tree equals the default branch tree!
   - Wait for `--plan` vs `--confirm`: during `--plan`, `_plan` returns `RowState.PENDING` with `"close template pull request #<n>"` in `changes` (alongside any branch repair changes if `changes` was non-empty). During `--confirm`, row 9 sends `PATCH /repos/{repo}/pulls/{number}` with `{"state": "closed"}`, leaves `ctx.template_pull = None` (closed PR gives row 10 no check and row 11 does not merge it!), and returns `Row(9, name, RowState.APPLIED, changes=..., reason=f"closed #{number} (changes no file)")`!
   - Also: because row 9 closes the empty PR, what happens on row 10? The closed PR gives row 10 no check (same rule as #7476), and on row 11 `ctx.template_adds_nothing` is `True` -> row 11 stays `SKIPPED` (`_ADDS_NOTHING_REASON` or `PRESENT` on second run). On the second confirmed run, `open_pull` returns `None`, `missing` is empty, `changes` is empty, so row 9 returns `RowState.PRESENT` with zero writes!
   - Also check commit vs tree comparison: compare `_tree_sha(session, repo, head)` vs `_tree_sha(session, repo, default_head)` when `pull is not None` and `default_head is not None` and `not missing`, OR check cleanly whether `head == default_head` / head commit tree equals default commit tree. Checking the Git commit `tree.sha` via `GET /repos/{repo}/git/commits/{sha}` works uniformly whether the branch has 1 empty commit (`tree_sha == default_tree_sha`, different commit SHAs!) or multiple commits whose net tree matches `default_head`! Wait — let's check what `test_an_owned_file_that_alone_differs_on_the_branch_is_restored_and_not_merged` fake GitHub supports in `tests/github/onboard/conftest.py` so we match the fake API endpoints!

## Risks

- A test in `test_onboard_rows.py` (`test_an_owned_file_that_alone_differs_on_the_branch_is_restored_and_not_merged`) previously asserted `{9: PENDING, 11: SKIPPED}` and on a confirmed run asserted `"adds no file"` on row 11 and `{9: PRESENT, 11: PRESENT}` on the second run. Updating that test (and adding dedicated tests for empty vs non-empty PRs) aligns it with #7888.
