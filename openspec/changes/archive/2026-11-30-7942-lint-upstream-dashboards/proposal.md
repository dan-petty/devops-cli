# Proposal: #7942

## Why

`devops grafana dashboards lint` applies the design rules to each dashboard. `docs/DESIGN.md` says that dashboards copied from upstream stay as they are published, and owner decision 7 of #4735 says the same. In dan-petty/homelab, 489 color, fill and unit errors in 7 upstream copies fail a required check.

## What Changes

- A dashboard with a `gnetId`, or with the tag `upstream`, is an upstream copy.
- The linter gives an upstream copy no color, color-mode, fill-opacity or unit finding. Each other finding stays.

## Capabilities

- `grafana-design-colors`: the color and unit rules apply to own dashboards only.

## Impact

The dashboards of a user that state a `gnetId` lose the design findings. No product dashboard states a `gnetId` or the tag.

## Feasibility

At dan-petty/homelab commit 5ccbd2e, five of the seven upstream copies state a `gnetId` (`k8s-views-*` and `seaweedfs`). `cloudnative-pg` and `argo-workflows-controller` state none, so they take the tag in that repository.

## Existing Tool Considered

The existing linter takes the rule. `gnetId` and `tags` are fields of the Grafana dashboard model. No new dependency.
