# Proposal: #10435

## Why
The `grade-check` step fails with Loki HTTP 400 `maximum number of series (500) reached`. The `COUNTS` query of the efficiency signal is sent with no window split. It keeps the label `version`, so its series grow with each release.

## What Changes
- The efficiency signal of the step reads its success counts with the window split of the other count queries.
- The query of the item samples keeps only the label `item`.

## Capabilities
- `roadmap-job-grades`: modified requirement "Split on the series limit".

## Impact
The step can end `Succeeded` again. It sends more Loki queries only after Loki refuses one.

## Feasibility
On 2026-12-17, `_query_expr(GradeQueryKind.COUNTS, "7d", ...)` with the time of the failed run got HTTP 400 from Loki, and `TOKENS_SUM` and `SECONDS_SUM` of the same window passed.

## Existing Tool Considered
The split helper `_query_count_split` of the project (#7064) does the work. A higher `max_query_series` in Loki only moves the limit, and the series grow with each release.
