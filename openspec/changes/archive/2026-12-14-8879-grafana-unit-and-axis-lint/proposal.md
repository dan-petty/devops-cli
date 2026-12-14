# Proposal: Lint Grafana panel units against CONST_GRAFANA_UNIT_IDS and require value axis titles (#8879)

## Why
C4 of `docs/DESIGN.md` requires a value axis title with its unit in parentheses and one unit id per quantity, but had no unit table and the linter only checked for missing units on `timeseries` and `stat` panels. Product dashboards used mixed duration units (`ms`, `d`, `s`) and omitted parenthesized units on value axis titles.

## What Changes
- Add the 16-row C4 unit table to `docs/DESIGN.md`, update the C4 example to `Latency, p95 (s)`, and name `#8879` in the Grafana row.
- Add `CONST_GRAFANA_UNIT_IDS` in `src/devops_cli/config/constants.py`.
- Add unit-table validation (field defaults and overrides across all panel types) and value-axis-title validation (`timeseries` and `barchart` unless `axisPlacement == "hidden"`) in `src/devops_cli/grafana/linter.py`, skipping upstream copies (`gnetId` or `upstream` tag).
- Convert `devops-ai-rag.json` RAG latency overrides from `ms` to `s` (dividing p50/p95/mean queries by 1000 and updating `tests/fixtures/dashboard_queries/devops-ai-rag.yaml`), convert `project-metrics.json` release cadence panels from `d` to `s` (`86400000` -> `1000`), and add parenthesized axis titles across all product dashboards.
