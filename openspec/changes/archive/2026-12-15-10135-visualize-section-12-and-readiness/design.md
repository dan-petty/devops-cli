# Design: Visualize Section 12 and readiness tables (#10135)

## Chart Builders

- `page.py` extends `_self_improvement_subsections` to return `(subsections, chart_specs)`. Each subsection carries `charts` (rendered in `.chart-grid`) and `collapse_table` (true when charts summarize the rows).
- All charts use existing Chart.js specs (`stacked-horizontal`, `horizontal-bar`) already supported by `web/src/chartRenderer.ts` and the executive color palette (`ok`, `warn`, `fail`, `neutral`, `cat1`–`cat6`).
- `presentation.py` builds `readiness_chart` (`chart-sre-readiness`) inside `build_sre_context` whenever `readiness_rows` is non-empty and registers it in the returned `sre_charts`.
- `review.html.j2` renders subsection charts in `.chart-grid` and wraps the subsection table in `<details class="figure-table">` when `sub.collapse_table` is true (and wraps `Table 1-3` in `<details class="figure-table">` beneath the readiness chart).
