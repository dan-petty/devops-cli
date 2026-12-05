# Design: #8246

## Context
ADR 0021 was superseded by ADR 0047 (Valkey coordination and cache keys), ADR 0048, and ADR 0049 (roadmap jobs in pods). Only comments outside `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` (held by #8264) are in scope here.

## Decisions
- Cite ADR 0047 in `k8s/devops/valkey-roadmap/kustomization.yaml` and `k8s/devops/valkey-roadmap/valkey.conf`.
- Drop ADR 0021 and keep/cite ADR 0049 in `configmap-roadmap-limits.yaml`, `workflowtemplate-roadmap-resolve.yaml`, and `workflowtemplate-roadmap-split.yaml`.

## Rejected alternatives
- Edit `configmap.yaml` and `configmap-sandbox.yaml` in this pull request: rejected because #8264 holds both files to combine pod-restarting ConfigMap hash edits with functional changes.
- Cite ADR 0048 in `configmap-roadmap-limits.yaml`: rejected because removing the superseded ADR 0021 keeps the existing ADR 0049 scope without widening the change.
