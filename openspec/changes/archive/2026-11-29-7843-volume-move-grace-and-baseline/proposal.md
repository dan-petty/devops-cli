# Proposal: #7843

## Why

Issue #7843 fixes two failures observed during a live `devops k8s volume move` on `devops/roadmap-service-home`:
1. `stop_workloads()` waited `300s` (`DEFAULT_K8S_VOLUME_MOVE_WAIT_SECONDS`), while `deployment/roadmap-service` uses `terminationGracePeriodSeconds: 660`, so `kubectl wait --for=delete` timed out before the pod stopped.
2. When a namespace enforces Pod Security `restricted` and files in the volume use restrictive permissions (`0600`), non-root `pv-migrate` (`UID 10000`) cannot read them. Labeling the namespace to `baseline` manually before `devops k8s volume move` fails because Argo CD `selfHeal` reverts the label before Step 1 pauses Argo CD.

## What Changes

This change alters observable CLI and cluster behavior, so it adds a spec delta to `local-path-volume-placement`:
- Reads each mounting workload's `spec.template.spec.terminationGracePeriodSeconds` (default `30s`) in `_read_workload` and waits `max(DEFAULT_K8S_VOLUME_MOVE_WAIT_SECONDS, grace + DEFAULT_K8S_VOLUME_MOVE_GRACE_BUFFER_SECONDS)` in `stop_workloads()`.
- Adds `--allow-baseline` to `devops k8s volume move` (default `False`). When set on a `restricted` namespace, Step 1 labels `pod-security.kubernetes.io/enforce=baseline` after pausing and settling Argo CD (with LIFO rollback to `restricted`), runs root `pv-migrate`, and Step 11 restores `enforce=restricted` before resuming Argo CD. On non-`restricted` namespaces, `--allow-baseline` is a no-op.

## Capabilities

- `local-path-volume-placement` (updated with grace-period wait scaling and opt-in `--allow-baseline` window).

## Impact

Fits cleanly in one pull request (`src/devops_cli/k8s/volume_move.py`, `src/devops_cli/commands/k8s/volume.py`, constants/defaults/messages/help, tests, and generated CLI docs). Default moves keep `restricted` Pod Security without lowering it automatically.

## Feasibility

Confirmed on the live `homelab-k3s` cluster during `uv run devops k8s volume move devops/roadmap-service-home --storage-class longhorn --access-mode ReadWriteMany --size 10Gi`: `kubectl wait pod/roadmap-service-756448c7b5-fdzxj` exited 1 at `5m 4s` (`300s` < `terminationGracePeriodSeconds: 660`), and `kubectl label ns devops pod-security.kubernetes.io/enforce=baseline --overwrite` was reverted to `restricted` by Argo CD `selfHeal` during `uv run` startup.

## Existing Tool Considered

Uses `kubectl` (`wait`, `label`) and `pv-migrate` directly; no new tool or library is built, and no existing module is deleted.
