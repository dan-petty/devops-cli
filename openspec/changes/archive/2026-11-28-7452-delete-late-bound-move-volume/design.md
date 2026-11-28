# Design

## Decisions
- Capture `metadata.uid` and `spec.volumeName` together via `kubectl get pvc <move_claim> --ignore-not-found -o json` before deleting the claim.
- If `spec.volumeName` is already set, set that volume's reclaim policy to `Delete` before deleting `<claim>-move`, preserving existing synchronous behavior with no extra PV list poll.
- If `<claim>-move` has a UID and no `spec.volumeName`, delete `<claim>-move` and then poll `kubectl get pv -o json` via `clock.monotonic()` and `clock.sleep()` up to `DEFAULT_K8S_VOLUME_MOVE_LATE_VOLUME_WAIT_SECONDS`, patching any PV with `spec.claimRef.uid == uid` to `Delete`.

## Rejected alternatives
- Waiting until `<claim>-move` binds before scaling workloads would narrow the race window but still leaves a window if claim creation or an early failure occurs before bind completes.
- Delegating orphaned volume deletion to scheduled Kyverno cleanup policies leaves stale `Released` volumes after failed CLI runs until a cluster schedule runs and cannot target a specific move UID synchronously.
