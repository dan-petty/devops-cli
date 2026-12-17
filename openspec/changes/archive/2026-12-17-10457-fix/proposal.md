# Proposal: #10457

## Why

`redis_exporter` leaves the empty buckets of each command out of its latency histogram. A sum of the
buckets over the commands then misses commands at the high bounds, and the latency panel reads far
too high.

## What Changes

`ServiceSpec` takes the field `latency_mean`. The latency panel then shows the mean from the `_sum`
and the `_count` of the histogram.

## Capabilities

- `service-dashboard-template`: a table can show the mean latency.

## Impact

No change for a table without the field.

## Feasibility

Prometheus of one cluster, 2026-12-17: the exporter gives
`redis_commands_latencies_usec_sum` and `_count` for each command. The new query returns a value in
each step of 7 days.

## Existing Tool Considered

PromQL divides the sum by the count. No new tool.
