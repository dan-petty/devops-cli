# Design

## Decisions

### Build the panels with the template, commit plain JSON

The SRE template already builds the four tiles and the two charts to the layout of `docs/DESIGN.md` (C12) with the token colors, so the panels reuse its builders with queries that read the Sloth records. A one-time script wrote the JSON into `roadmap-pipeline.json`, which stays a hand-kept file like its other panels.

### The SLI over the window is a mean of 1-hour ratios, sampled each hour

The Sloth groups record no ratio over the 28-day window. The mean of the 1-hour error ratio, one sample each hour, covers each hour of the window once. It leaves out an hour with no events (`x == x` drops NaN). The first form, `[28d:5m]`, fails under the sample cap of promtool and costs 12 times more in Prometheus.

### The worst row sets the `rounds` panels

A mean of the ratios of the rows hides the row that spends the budget, so each `rounds` panel takes `max` over the rows of `$repo`.

### The dashboard may read `slo:*`

The test that each query names a `devops_cli_*` series allows `slo:*` series on this dashboard only, and each one must be a record name of `SLO_RECORD_NAMES`.

## Rejected alternatives

- A second dashboard for the pipeline SLOs. Rejected: C15 puts the SLO row first on the dashboard of the service.
- A mean of the ratios of the rows. Rejected: it does not weigh the rounds of each row.
- A recording rule for the 28-day ratio. Rejected: it changes the Sloth rule groups, which `slo_rules.py` renders.
