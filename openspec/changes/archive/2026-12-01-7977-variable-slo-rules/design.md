# Design

## Decisions

- A rule sums by the labels of the variable matchers, so a chart can apply the same matchers to the record.
- A chart divides the sums of the records, so a workload with two ports counts both, as the direct query does.
- The template reads the matchers of a selector, and refuses a selector that holds anything else.

Owner decision (2026-11-30): keep both charts on recording rules that the selectable dashboard can filter.

## Rejected alternatives

- No history charts for a spec with variables: the owner keeps both charts.
- Direct queries in the charts: the dashboard lint refuses a fixed window in a time series (#4743).
- Record the ratio of each service: a ratio of two ports cannot be added.
