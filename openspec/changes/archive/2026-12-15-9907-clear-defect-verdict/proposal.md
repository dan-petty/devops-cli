# Proposal: #9907

## Why
`devops pr check-readiness` and `devops pr monitor` do not fail a pull request head that holds an open defect review record, and neither `IssueComment` nor `ReviewRecord` tracks `updated_at` for ordering edited records.

## What Changes
- Add `updated_at: datetime | None = None` to `IssueComment` in `src/devops_cli/github/client.py` and `ReviewRecord` / `parse_review_record` / `read_pr_review_records` in `src/devops_cli/github/review_records.py`.
- Add `BlockerKind.DEFECT`, `BlockerKind.DEFECT_UNREAD` (included in `READ_FAILURE_KINDS`), `MergeReadiness.defect_state`, and injectable `review_records_reader` in `src/devops_cli/github/merge_readiness.py`.
- Derive the head commit defect state by ordering current-head review records on last-write time (`updated_at` fallback `created_at`), failing closed on ties and read errors, and ignoring records on older heads.
- Print `Defect: open` or `Defect: clear` on its own line in `_render_merge_readiness` (`src/devops_cli/commands/pr.py`), omitting the line when review records cannot be read.

## Capabilities
- `pr-review-records`: carry `updated_at` on `IssueComment` and `ReviewRecord`.
- `pr-merge-readiness`: derive head-commit defect verdict, fail closed on ties and unread records, and print the `Defect:` state line.

## Impact
- `src/devops_cli/github/client.py`, `src/devops_cli/github/review_records.py`, `src/devops_cli/github/merge_readiness.py`, `src/devops_cli/commands/pr.py`, `src/devops_cli/lang/en/messages.py`.

## Feasibility
Confirmed against `src/devops_cli/github/review_records.py`, `src/devops_cli/github/merge_readiness.py`, and `#9793` (closed).

## Existing Tool Considered
Alternatives check of 2026-12-14 (`Tool: none found`) considered `palantir/policy-bot`, which posts status checks and does not derive or clear per-head review record defect verdicts or print a `Defect:` line; building in place takes about 12,000 tokens and 3 hours.
