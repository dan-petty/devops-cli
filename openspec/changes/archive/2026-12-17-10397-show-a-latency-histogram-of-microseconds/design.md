# Design

## Decisions

- The field names the unit of the buckets, not a factor, so a table cannot give a wrong power of 10.
- The query divides the quantile, and the panel keeps the unit `s`.

## Rejected alternatives

- The Grafana unit `µs` on the panel: `CONST_GRAFANA_UNIT_IDS` holds one unit for each quantity (#8879).
- A field with a free factor: it takes each wrong value.
