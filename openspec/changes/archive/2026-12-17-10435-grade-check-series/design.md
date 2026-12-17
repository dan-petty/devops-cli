# Design

## Decisions
- Use `_query_count_split` for the efficiency counts. Counts of two windows that do not overlap add up.
- Add `| keep item` to the item samples query, so its series follow the items and not each label of a line.

## Rejected alternatives
- A higher `max_query_series` in Loki: the series grow with each release.
- Remove the label `version` from the `COUNTS` query: the grade report uses it.
