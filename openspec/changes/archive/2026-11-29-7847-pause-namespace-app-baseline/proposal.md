# Proposal: #7847

## Why

Issue #7847 fixes a live failure observed when running `devops k8s volume move --allow-baseline` on `devops/roadmap-service-home`: the claim and Deployment belong to Argo CD Application `devops`, whereas `Namespace/devops` carries `argocd.argoproj.io/tracking-id: base:/Namespace:argocd/devops`. Because `plan_volume_move` only paused `devops` plus `argocd.root_applications` (`bootstrap`, `cluster`), Argo CD Application `base` (`automated.selfHeal: true`) reverted `pod-security.kubernetes.io/enforce=baseline` back to `restricted` right after Step 1, causing Step 4 `pv-migrate` pods to fail Pod Security admission.

## What Changes

This change updates runtime pause ordering when `baseline_window` is active (`--allow-baseline` on a `restricted` namespace), so it carries a spec delta for `local-path-volume-placement`:
- Replaces `_enforces_restricted(namespace, context)` with `_namespace_state(namespace, context)` returning both `enforces_restricted` and `_tracked_application(namespace_obj)`.
- When `baseline_window` is `True` and the namespace has a tracking Application, appends that Application to `applications` passed to `_pause_order`, ensuring Step 1 pauses and settles it before relabeling the namespace to `baseline`, and Step 11 (or rollback) restores `restricted` before resuming it.
- Leaves default moves without `--allow-baseline` unchanged.

## Capabilities

- `local-path-volume-placement` (adds requirement to pause the namespace-tracking Argo CD Application during an `--allow-baseline` window).

## Impact

Fits cleanly in one pull request (`src/devops_cli/k8s/volume_move.py`, `tests/k8s/test_k8s_volume_move.py`, and OpenSpec files). No CLI flags, messages, or docs change.

## Feasibility

Confirmed on the live `homelab-k3s` cluster via `kubectl get ns devops -o jsonpath` (`tracking-id: base:/Namespace:argocd/devops`) and `kubectl get events -n devops` showing `pv-migrate-volume-move-cd115728-clusterip-rsync` rejected by `PodSecurity "restricted:latest"` while `base` ran with `automated=true, selfHeal=true`.

## Existing Tool Considered

Reuses the existing `_tracked_application` and `_pause_order` Argo CD helpers with `kubectl`; no external tool is replaced and no module is deleted.
