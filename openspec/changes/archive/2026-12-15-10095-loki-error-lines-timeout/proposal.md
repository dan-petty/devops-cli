# Proposal: Slice long regex Loki metric queries to prevent 502 timeouts

## Why
During 7-day project reviews, `loki.error_lines_top` executes a single un-split `topk(10, sum by (namespace, container) (count_over_time({namespace=~"..."} |~ "(?i)error" [604800s])))` query across all project namespaces, hitting the 30 s upstream gateway timeout (HTTP 502) while `logging/loki-0` is healthy (`#10095`).

## What Changes
- Update `read_loki()` in `src/devops_cli/roadmap/project_review/readers.py` to detect additive regex/multi-stream `count_over_time(... [<N>s])` queries (with optional outer `topk(k, ...)`) whose range exceeds 12 hours (`43200s`), slice them into contiguous `<= 12h` instant sub-queries, sum matching label series in Python, and apply `topk(k)` over the exact combined totals.
- Keep short queries and single-stream exact-match queries (such as `loki.alternatives_checks`) as single instant queries.
- Add unit tests in `tests/roadmap/project_review/test_review_readers.py`.

This change fits one pull request.

## Feasibility
Confirmed live against cluster Loki (`logging/loki-0`) for window `2026-W50`: the un-split 7-day query timed out with HTTP 502 after 30.3 s, whereas slicing into daily chunks completed with zero errors and returned all top 10 `(namespace, container)` series (peak slice 14.8 s; 12 h slices provide >4x headroom under the 30 s proxy limit).

## Existing Tool Considered
Uses Loki's native `/loki/api/v1/query` instant endpoint through existing `query_loki_metrics()`. No external dependency or new service is required, and no internal code is deleted.
