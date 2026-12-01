# Design

## Decisions

- A legend that names a label, or `__auto`, marks a series for each value of the label.
- A time series with the draw style `bars` is no line chart.

Owner decision (2026-12-01): allow colors on these charts, and correct the fill rule in the lint.

## Rejected alternatives

- Show 3 series and Other on each such chart: the owner keeps each series.
- Remove the fill keys from the panels: the lint would pass by a gap, and the rule would stay wrong.
