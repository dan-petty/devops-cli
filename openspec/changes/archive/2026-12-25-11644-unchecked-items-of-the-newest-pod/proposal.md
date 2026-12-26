# Proposal: #11644

## Why
The panel of the unchecked items in `k8s/devops/dashboards/roadmap-service-telemetry.json` adds the values of all pods in the time range (#11644). Each `roadmap-sweep` pod sends the gauge under its own `instance`, so each ended pod leaves one more series. The number grows with the range: 31 for 6 hours and 775 for 7 days, while the newest pod sent 4. The panel of the oldest check age beside it has the same cause: it takes the maximum over all pods.

## What Changes
- The panels "Unchecked: unchecked items by repository" and "Age: oldest check age by repository" read the pod that reported last in the time range, for each repository.
- The promtool case of the two panels has three sweep pods.
- The requirement of these panels names the dashboard that holds them.

The change fits one pull request.

## Capabilities
- `metric-instruments`: the requirement of the alternatives panels names `roadmap-service-telemetry.json` and the newest pod.

## Impact
The two panels show lower and correct values. The titles no longer end with "in the range". No alert rule changes: `RoadmapServiceAlternativesNotSearching` reads the newest pod already.

## Feasibility
Queries on the cluster on 2026-12-25 for `dan-petty/devops-cli`:

- `sum by (repo) (last_over_time(...))` gives 12, 31, 318 and 775 for the ranges 1 h, 6 h, 1 d and 7 d.
- The new query gives 4 for each of these ranges, and for 30 d. It takes 0.4 s for 7 d and 5.5 s for 30 d.
- For `dan-petty/dreamscaper` and 7 d, the old age query gives 2151163 s and the new one 758 s.

## Existing Tool Considered
PromQL covers the need. The panels "Suspension: suspended rows by repository and row" and "Webhooks: failed webhook deliveries by code" of this dashboard have the same query form. The change adds no code and deletes none.
