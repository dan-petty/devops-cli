# Design

## Decisions
- Add `series_str` on `PrometheusSeries` (`name{k="v"}`, `name`, `{k="v"}`, `{}`) while leaving `label_str` unchanged for `cluster_context.py` LogQL metric rendering.
- Add `--format`/`-f` and `--json` (default `table`) to `query` and `query-range`, emitting `{"query": expr, "status": result.status, "series": ...}` via `emit_serialized` before empty-series table warnings.

## Rejected alternatives
- Shelling out to `promtool query`: rejected because it bypasses `prometheus.url` and egress level controls.
