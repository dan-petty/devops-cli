# Design

## Decisions
- **String-masked PromQL token inspection**: Reuse `promql._strip_strings` and `promql._tokens` to find matrix range selectors `[window]` inside `rate`/`irate`/`increase`/`delta` calls (without false positives from regex character classes like `[0-9]` inside `{...}` label matchers), `or vector(0)` fallbacks, `by (...)` labels, and positive (`=`/`=~`) label matchers.
- **Scope split for rules**: Rules 1–4 inspect Prometheus targets on graph panels (`timeseries`, `graph`, `barchart`); Rule 5 inspects Prometheus targets across all panel types (`unit in {"s", "ms"}` and `"histogram_count"` without a `byFrameRefID` unit override for that `refId`).
- **Collapsed rows and inherited datasources**: Flatten row `panels` recursively for `panel_count`, id checks, target checks, and datasource checks; keep layout overlap checks scoped per sibling group so collapsed rows stacking dynamically in Grafana do not false-positive. Targets without an explicit datasource inherit `panel.datasource` so nested Loki/Pyroscope panels lint properly.
- **Burn-rate recording rules**: `service_dashboard.py` exposes `burn_rate_rules(spec)` and writes `<uid>-rules.yaml` next to `<uid>.json` in `write_dashboards`. `_burn_chart` queries `slo:<safe_uid>_burn_rate:<window>`.

## Rejected alternatives
- **Regex scan without stripping string literals**: Rejected because regex character classes like `status_code=~"[0-9]+"` match naively as `[0-9]` fixed windows.
- **Exempt lists for shipped product dashboards**: Explicitly rejected; all product dashboards lint clean with no exemptions.
