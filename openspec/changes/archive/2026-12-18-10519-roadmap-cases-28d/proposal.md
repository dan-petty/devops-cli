# Proposal: #10519

## Why

`devops k8s check` refuses the promtool cases of `devops-roadmap-service.json`. The cases query
30 days, and the generated dashboard queries 28 days, the SLO window.

## What Changes

The cases query 28 days. A test renders them against the dashboard that the generator builds, so a
change of a query with no change of the case fails.

## Capabilities

No change of a requirement.

## Impact

`devops k8s check` runs the cases of the roadmap Service dashboard again.

## Feasibility

The new test fails on the cases of `main` with "is not the query of its target".

## Existing Tool Considered

`promtool test rules` and the case renderer of the project, which already refuses a stale query.
