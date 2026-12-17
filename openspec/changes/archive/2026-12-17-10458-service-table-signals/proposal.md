# Proposal: #10458

## Why

A runner Job is named `<workload>-<repository>-<number>-<hash>`, so no kind of `ServiceSpec` gives
its pod names. The saturation, capacity and log queries of a table of runner Jobs return nothing.

## What Changes

`ServiceSpec` takes the field `pods`, a pattern of the pod names in place of the pattern of `kind`.

## Capabilities

- `service-dashboard-template`: a table can name its pods.

## Impact

No change for a table without the field.

## Feasibility

Prometheus of one cluster, 2026-12-17, 7 days: the runner Job pods have CPU and memory limits,
requests and use. With a pattern of their names, each pod query of the table returns data.

## Existing Tool Considered

The field is part of the project's own dashboard template. No outside tool builds these queries.
