# Proposal: #8692

## Why

The time series of the 6 product dashboards (Grafana folder dan-petty/devops-cli) draw each line in the Grafana color `text`. Grafana renders of 2026-12-05 show 3 grey latency lines that cannot be told apart, and 8 jobs in one grey on the GitHub quota panel. The Service dashboard (`devops-sre-service`) gives each series the color, dash and width of its slot. The owner wants the product dashboards to have the colors of the Service dashboard.

## What Changes

- Each time series of fixed series takes the overrides of the Service template: series 1 `color.data.cat.1` solid, series 2 `color.data.cat.2` with the dash `[10, 10]`, series 3 `text` with the dash `[30, 3, 3]`, 1.5 px. A reference line is 1 px with the dots `[0, 10]` in its role color.
- Each time series of one line for each label value shows the 2 largest entities over the time range and Other (owner decision, 2026-12-05). A Loki time series, which has no `@` modifier, uses `palette-classic`.
- Two panels with two kinds of series change form: "Gateway Requests and Tokens by Caller" becomes two panels, one for each unit, and "GitHub rate limit: used and limit by resource" shows the share of the limit used. The answers 304 of the GitHub core panel move to the stat "Free answers: 304 count in the range", and "Fix-checks: fix-checks jobs per hour by result" puts its unknown results in its third series.
- The dashboard lint refuses a fixed-color time series of 2 or more series with a query that has no color override, and a query of one line for each label value with no `topk`. The range rule accepts a window that `@ end()` or `@ start()` pins.
- A test keeps the expression of each promtool case equal to the query of its panel.

## Capabilities

- `grafana-design-colors`: the series color rule and the colors of the product time series.
- `grafana-dashboard-lint`: the range rule accepts a pinned window.
- `github-api-metrics`: the GitHub API row panels.
- `gateway-caller-telemetry`: the caller panels of the AI spend dashboard.

## Impact

The per-label time series show 3 lines in place of up to 54. The bar gauges and tables keep the full breakdown. Each ranked query runs a subquery over the time range once, because the `@` modifier makes it the same at each step: on the live Prometheus each query took less than 2 s over 24 h.

## Feasibility

Grafana renders and the dashboard JSON on 2026-12-05 confirmed the grey lines. On the live Prometheus, the 2 entities and Other of each summed panel added up to the old total, such as 318,568 + 68,438 + 14,416 = 401,422 core requests in 24 h.

## Existing Tool Considered

Grafana has no custom palette for a variable number of series: its modes are `palette-classic`, `shades` and the continuous schemes. The PromQL functions `topk` and `sum_over_time` and the `@` modifier give a fixed rank over the range. The existing linter and the promtool harness of #4680 take the checks. No new dependency.
