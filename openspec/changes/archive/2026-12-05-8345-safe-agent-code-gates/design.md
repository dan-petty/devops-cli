# Design

## Decisions
- **Part A (G1)**: `_allowed` in `src/devops_cli/roadmap/claim.py` permits an agent claim of `owner/service` only when `store.open_pulls()` has no open pull request for the issue, `store.branch_names()` has no branch matching the issue number, and `item.job_record` has neither `implement.published_sha` nor `implement.result == "drafted"`.
- **Part B (G2)**: `devops gh issue close` adds `IssueCloseReason.DUPLICATE`, `--duplicate-of`, and `--confirm`. When `--reason duplicate` is used without `--dry-run`, `--confirm` is required (printing the plan otherwise); before running `gh`, it checks same-repository target identity (`m != n`, no cross-repo ref), queries GitHub REST via `run_gh(["api", ...])` to confirm `n` has zero open children (`sub_issues_summary`) and zero open pull requests and `m` is an issue (not PR) that is open or closed as `completed`, requires a comment naming `#<m>` (defaulting to `Duplicate of #<m>.`), refuses during an intake run or for intake-flagged issues in the same run, and enforces the 20-close per-run cap tracked via `passthrough.py`.
- **Part C (G3) & Part D (G6)**: Keep code gates untouched; post G3 comments on #8227 and #7497 and record G1–G6 verdicts plus the G6 revisit condition (7 consecutive passing reconcile days and #3066 closed) in ADR 0052, citing ADR 0038 without superseding it.

## Rejected alternatives
- **Supersede ADR 0038 in this PR**: Deferred to the dedicated owner-decisions lane follow-up so citation moves stay out of this change.
- **Keep refusing `--duplicate-of` or substitute `not planned`**: Loses GitHub duplicate timeline links read by `consolidate` and misapplies the `#2223` intake-only rule.
- **Check only open PRs on G1**: Misses a pushed Service branch (`feat/42-slug`) or a passed `publish` job record whose branch was removed.
