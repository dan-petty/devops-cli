## ADDED Requirements

### Requirement: Undo cleans up late-bound move volumes
When `<claim>-move` holds a UID and no `spec.volumeName` at undo time, the undo SHALL delete `<claim>-move`, poll PersistentVolumes within a bounded time, and set the reclaim policy of every PersistentVolume whose `spec.claimRef.uid` matches that UID to `Delete`.

#### Scenario: Volume appears after the delete
- **WHEN** undo runs on an unbound `<claim>-move` claim and a PersistentVolume with the move claim UID appears after deleting the claim
- **THEN** undo patches `spec.persistentVolumeReclaimPolicy` of that PersistentVolume to `Delete`

#### Scenario: Late volume appears on a later read within the wait
- **WHEN** `kubectl get pv -o json` returns no matching PersistentVolume on the first read after delete and returns one within the bounded wait
- **THEN** undo polls within the bounded wait and patches that PersistentVolume to `Delete` before returning
