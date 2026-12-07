# Proposal: #8940

## Why
`devops prometheus query` and `devops prometheus query-range` format series using `PrometheusSeries.label_str`, which strips `__name__`. Vector aggregations such as `count by (__name__) ({job="roadmap-service"})` therefore render every row as `(no labels)` with no metric name, and neither command exposes `--format json` / `--json`.

## What Changes
- Add `PrometheusSeries.series_str` in `src/devops_cli/models/prometheus.py` to format series in PromQL selector syntax (`name{k="v"}`, `name`, `{k="v"}`, or `{}`), while preserving `label_str` for LogQL callers.
- Use `series_str` in `devops prometheus query` (renaming the `Labels` column to `Series`) and `devops prometheus query-range`, and add `--format`/`-f` (`table`, `json`, `yaml`) and `--json` via `resolve_format` and `emit_serialized` to emit `query`, `status`, and `series` preserving full `labels` (including `__name__`).
- Regenerate `docs/commands/prometheus.md` via `devops docs generate`.

## Capabilities
- `monitoring-api-commands`: `devops prometheus query` and `query-range` include `__name__` via `series_str` and support `--format` / `--json`.

## Impact
- `src/devops_cli/models/prometheus.py`
- `src/devops_cli/commands/prometheus.py`
- `docs/commands/prometheus.md`
- `tests/models/test_prometheus_models.py`
- `tests/commands/test_prometheus.py`

## Feasibility
Confirmed in `src/devops_cli/models/prometheus.py:18-20` and `src/devops_cli/commands/prometheus.py:160-165,219-223,258-302`.

## Existing Tool Considered
`promtool query` supports `promql` and `json` output formats, but ignores `devops` `prometheus.url` and egress settings. Extending `PrometheusSeries` and reusing `resolve_format`/`emit_serialized` keeps configuration and egress enforcement intact.
