# Design

## Decisions
- **Standalone ADR for multi-item pull requests**: Write `docs/adr/0058-related-items-share-one-pull-request.md` stating that one pull request delivers one issue or related issues that edit the same files, with each issue closed explicitly and archived in its own OpenSpec archive folder. Per `docs/adr/README.md`, ADR `0013` (`status: superseded`, `superseded-by: ["0050"]`) is not amended.
- **Complete closing-issue read check**: `closing_issues_were_read` returns `MESSAGES.pr.grounding_closing_unread` whenever `closing.error` is set or `closing.total != len(closing.issues)` so truncated GraphQL reads are blocked rather than hiding uninspected issues.
- **Per-issue predicate evaluation**: `Grounding.issues` and `Grounding.own_issues` expose all read closing issues when `closing` is complete and non-empty. Each rule checks all closed issues and reports the first violating issue with its reference/number; `writes_only_its_own_record` accepts archive folders for any closed own issue (`int(match.group("issue")) in own_numbers`) and allows `openspec/specs/` edits when at least one closed issue's archive is added.
- **Backward compatibility for callers**: Keep `grounding_closes_no_issue` wording for zero closing issues and format `grounding_record_written` identically when one issue is closed while joining issue numbers/folders when multiple issues are closed.

## Rejected alternatives
- **Merge related issues before implementation**: Loses per-issue tracking and requires rewriting existing OpenSpec plans.
- **Share one OpenSpec change folder across multiple issues**: Breaks the repository one-issue-per-change-folder invariant.
- **Keep `closes_one_issue` or only check the first closed issue**: Leaves stale naming and lets a second closed, foreign, or unlabelled issue bypass grounding.
