## 1. Update Manifest Comments

- [x] 1.1 Replace ADR 0021 comments with ADR 0047 in `k8s/devops/valkey-roadmap/kustomization.yaml` and `valkey.conf`, and with ADR 0049 in `configmap-roadmap-limits.yaml`, `workflowtemplate-roadmap-resolve.yaml`, and `workflowtemplate-roadmap-split.yaml`, leaving `configmap.yaml` and `configmap-sandbox.yaml` unchanged.

## 2. Verification

- [x] 2.1 Verify zero ADR 0021 citations remain outside the two ConfigMaps and run `uv run pre-commit run kubeconform --hook-stage manual --all-files`.
