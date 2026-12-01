# Proposal: #7977

## Why

The burn rate and budget charts of a service dashboard read Prometheus recording rules (#4743). For a spec with `variables`, the rules held the text `$namespace` and `$workload`, which Prometheus does not fill in, and both charts read one record, so they followed no selection. Both charts were empty.

## What Changes

- A spec with `variables` records the requests and the failed requests of the 1 h, 6 h and SLO windows, summed by the labels that its variable matchers name, with only the other matchers.
- Each chart computes its ratio from those records with the variable matchers.
- A spec with `variables` and `good_events`, or with matchers that cannot be read, is refused.
- The rules and the dashboard of a spec with no variables do not change.

## Capabilities

- `service-dashboard-template`: the recording rules of a spec with variables.

## Impact

The environment loads the rules file into its Prometheus, as before. The rules of a spec with variables cover each service of the request metric.

## Feasibility

On the dan-petty/homelab cluster on 2026-11-30, the six new rule expressions of its generic spec give 3 to 24 series, and the 30-day sum evaluates in 0.55 s.

## Existing Tool Considered

Prometheus recording rules and `promtool test rules`, in use. Sloth (#7504) writes rules per service and has no form for a variable dashboard. No new dependency.
