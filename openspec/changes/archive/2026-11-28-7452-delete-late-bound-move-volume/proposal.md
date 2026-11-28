# Proposal: #7452

## Why
The undo of `<claim>-move` in `src/devops_cli/k8s/volume_move.py` reads `.spec.volumeName` before deleting `<claim>-move`. Under a StorageClass with `Immediate` binding and reclaim policy `Retain`, such as `longhorn`, the provisioner can bind a PersistentVolume right after an early failure triggers undo and claim deletion, leaving an orphaned `Released` PersistentVolume behind.

## What Changes
- Capture both `metadata.uid` and `spec.volumeName` from `<claim>-move` before deleting the claim in `_discard_move_claim`.
- Preserve pre-delete `Delete` patching when `spec.volumeName` is set.
- When `<claim>-move` had a UID and no `spec.volumeName`, poll `kubectl get pv -o json` within a bounded wait (`DEFAULT_K8S_VOLUME_MOVE_LATE_VOLUME_WAIT_SECONDS`) after deleting `<claim>-move` and set the reclaim policy of every PersistentVolume matching `spec.claimRef.uid` to `Delete`.

## Capabilities
- `local-path-volume-placement`: Clean up PersistentVolumes bound to `<claim>-move` after undo deletes the claim.

## Impact
- `src/devops_cli/k8s/volume_move.py`: Adds `_move_claim_ref`, `_claim_ref_volumes`, and `_discard_late_volumes` to `_discard_move_claim`.
- `src/devops_cli/config/defaults.py`: Adds `DEFAULT_K8S_VOLUME_MOVE_LATE_VOLUME_WAIT_SECONDS` and `DEFAULT_K8S_VOLUME_MOVE_LATE_VOLUME_POLL_SECONDS`.
- `tests/k8s/test_k8s_volume_move.py`: Adds regression tests for immediate and polled late-bound PV cleanup.

## Feasibility
Confirmed in `src/devops_cli/k8s/volume_move.py:1115`.

## Existing Tool Considered
Alternatives check recorded `in-use` for `kyverno/kyverno`, which only runs cluster-wide schedules and cannot capture the move claim UID or perform synchronous bounded cleanup inside CLI undo.
