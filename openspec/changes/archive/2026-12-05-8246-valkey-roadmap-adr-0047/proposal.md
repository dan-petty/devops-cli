# Proposal: #8246

## Why
ADR 0047, ADR 0048, and ADR 0049 superseded ADR 0021 (#8240). Outside the two ConfigMaps deferred to #8264 (`k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`), five `k8s/devops/` files still cite ADR 0021 in comments (`valkey-roadmap/kustomization.yaml`, `valkey-roadmap/valkey.conf`, `configmap-roadmap-limits.yaml`, `workflowtemplate-roadmap-resolve.yaml`, and `workflowtemplate-roadmap-split.yaml`).

## What Changes
- Update comments in `k8s/devops/valkey-roadmap/kustomization.yaml` and `k8s/devops/valkey-roadmap/valkey.conf` to cite ADR 0047.
- Remove the stale ADR 0021 citation from `k8s/devops/configmap-roadmap-limits.yaml` (keeping ADR 0049) and cite ADR 0049 in place of ADR 0021 in `k8s/devops/workflowtemplate-roadmap-resolve.yaml` and `k8s/devops/workflowtemplate-roadmap-split.yaml`.
- Leave `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` untouched (#8264).
- Documentation comment updates only (`skip_specs: true`).

## Capabilities
None (comment-only documentation updates).

## Impact
- `k8s/devops/valkey-roadmap/kustomization.yaml`
- `k8s/devops/valkey-roadmap/valkey.conf`
- `k8s/devops/configmap-roadmap-limits.yaml`
- `k8s/devops/workflowtemplate-roadmap-resolve.yaml`
- `k8s/devops/workflowtemplate-roadmap-split.yaml`

## Feasibility
Confirmed via `git grep -n -E 'ADR[ -]?0021' -- k8s/` and inspecting ADR 0047 and ADR 0049.

## Existing Tool Considered
Alternates check of 2026-12-03 recorded `not-applicable` (`docs` class): no external tool replaces inline YAML comment citations in project manifests.
