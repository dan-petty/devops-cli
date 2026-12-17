# Design

## Decisions

The panel shows one line, the mean. The template finds the two series by the `_bucket` name of
`latency`, and keeps its matchers.

## Rejected alternatives

- The quantile gauge `redis_latency_percentiles_usec` of the exporter: it covers the time since the
  server started, for one command, and quantiles of commands cannot be summed.
- Fill the missing buckets: PromQL has no operator that does this in a range selector.
