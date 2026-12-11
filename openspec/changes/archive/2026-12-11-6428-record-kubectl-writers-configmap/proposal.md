# Proposal: #6428

## Why

The k3s API audit log records every write to `devops-cli-config` at level `Metadata` (`dan-petty/homelab#314`), including direct `kubectl edit` and `kubectl patch` changes, but `k8s/README.md` still states that no record stays behind after a direct write and documents no audit-log query.

## What Changes

- Document the 7-day API audit writer query in `k8s/README.md` (filtering exact settings ConfigMap names via `IN("devops-cli-config", "devops-cli-config-overrides", "devops-cli-config-sandbox")`, excluding `dryRun=All`, noting `--audit-log-path` and multi-server clusters, and explaining `kubectl-edit`, `kubectl-patch`, `argocd-controller`, and `kubectl-client-side-apply`).
- Document the audit metadata-only count query in `k8s/README.md` (asserting `0` events hold `requestObject` or `responseObject`).
- Correct the `kubectl edit` bullet in `k8s/README.md` to state that Argo CD self-heal restores git fields, `deploy-stack` restores native clusters, and the API audit log records each writer.

## Capabilities

- `k8s-configmap`: Document kubectl + jq audit-log queries for ConfigMap writers and metadata-only verification.

## Impact

- `k8s/README.md`, `openspec/specs/k8s-configmap/spec.md`.

## Feasibility

Verified the exact query structure and `--audit-log-path` (`k3s-audit.log`) directly against `k8s/README.md` and `dan-petty/homelab#314`.

## Existing Tool Considered

Uses `kubectl get --raw` and `jq` directly instead of building a custom `devops k8s audit-check` command (withdrawn in the 2026-12-04 update; saves ~150 lines, ~40k tokens, and 2 hours).
