# Proposal: #10397

## Why

The latency panel of the SRE template reads the buckets of the histogram as seconds. A histogram that counts microseconds, such as `redis_commands_latencies_usec_bucket` of the Valkey exporter, draws values that are 1,000,000 times too high, so dan-petty/homelab turns its latency panel off.

## What Changes

- `ServiceSpec` takes the field `latency_unit`: `s` (default), `ms` or `us`, the unit of the buckets of `latency`.
- Each latency query divides its quantile by 1,000 or 1,000,000, so the panel keeps the unit `s`.

## Capabilities

### Modified Capabilities

- `service-dashboard-template`: the latency panel of a histogram of another unit.

## Impact

- A spec with no `latency_unit` builds the same dashboard as before.
- dan-petty/homelab can set `latency_unit = "us"` and turn the latency panel of `devops-valkey` on (homelab#301).

## Feasibility

- The premise is confirmed: the template writes the unit `s` and no scale.
- The issue proposes the Grafana unit `µs`. The C4 unit table of `docs/DESIGN.md` gives one unit for a duration, `s`, and `devops grafana dashboards lint` refuses another, so the query scales the value.

## Existing Tool Considered

PromQL division does the work, and Grafana shows a small number of seconds as milliseconds or microseconds by itself. The build is one field and one mapping: about 10 lines and 5,000 tokens.
