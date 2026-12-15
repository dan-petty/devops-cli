# Design: Slice long regex Loki metric queries to prevent 502 timeouts

## Decisions
1. **12-hour slice window (`43200s`)**: Measured 24 h slices peaked at 14.8 s on a high-volume day; 12 h slices cut per-request scan cost in half (~3–7 s per slice) while keeping a 7-day window to 14 lightweight HTTP calls.
2. **Exact aggregation before `topk`**: Strip outer `topk(k, ...)` from each sub-query so every slice returns all `(namespace, container)` series, sum exact counts per label tuple in Python, then sort descending and apply `topk(k)`. This produces the exact mathematical equivalent of the un-split 7-day query without missing series that rank below `k` on individual slices.
3. **Selective slicing**: Only slice additive `sum(... count_over_time(... [<N>s]))` expressions when `N > 43200` and the query contains regex/multi-stream matching (`|~` or `=~`). Single-stream substring queries (`loki.alternatives_checks`) and short windows remain single instant queries.

## Rejected Alternatives
- **Raising ingress/Loki proxy timeout**: Rejected because it leaves heavy single-query scans competing for Loki memory and still fails as log volume grows.
- **Reducing the metric window from 7 days to 24 hours**: Rejected because it silently changes the meaning of a 7-day weekly review metric.
