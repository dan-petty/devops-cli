# Design

## Decisions

- **Mirror `gh issue reopen` structure**: `issue_transfer_args(number, destination_repo, *, repo=None)` builds `["gh", "issue", "transfer", str(number), destination_repo, *_issue_repo_flags(repo)]`, invoked via `_run_gh_passthrough(..., max_retries=0)` and `plan_issue_transfer` for `--dry-run`.
- **Register `"gh issue transfer"` as a `write` pass-through entry and GraphQL porcelain command**: Reuses `_WRITE_REFUSED_OPTIONS`, `_WRITE_PAGE_RULE`, owned `-R/--repo`, and `("issue", "transfer")` in `CONST_GH_GRAPHQL_PORCELAIN_COMMANDS` so GraphQL pacer accounting matches `gh issue transfer`'s underlying `transferIssue` mutation.
- **Leave `devops gh api` agent guard unchanged**: Repository transfers remain blocked while issue transfers go through the scoped porcelain command.

## Rejected alternatives

- **Ad-hoc `devops gh api graphql` `transferIssue` mutation**: Forces agents to query issue and destination repository node IDs manually on every transfer and misses `devops` dry-run planning and uniform CLI discoverability.
