# Design

## Decisions
- Keep `timeout: float = 10.0` as the default in `execute_loki_query` and `read_loki_window` so unrelated callers keep their existing bound.
- Slice `_read_decision_records` into 1-day windows (`_DECISION_SLICE = timedelta(days=1)`) with `_DECISION_QUERY_TIMEOUT_SECONDS = 30.0`, because live 1-day reads take ~3.1 s while 7-day reads already exceed 10 s.
- Deduplicate `(entry.timestamp, entry.line)` across slice boundaries so an entry at a boundary is counted once.

## Rejected alternatives
- **Raise the global default timeout in `execute_loki_query`.** Rejected because other callers expect a fast 10 s timeout, and a single 28-day query already exceeds 25 s on live Loki.
