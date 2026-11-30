# Design

## The check

`src/devops_cli/k8s/volume_check.py` holds the pure check. It takes a list of Node objects and a list of PersistentVolume objects and returns one finding for each offending volume. The objects are the SDK objects of the client, or the dictionaries of a raw API reply, so the check reads each field through one helper that accepts both forms (the pattern of `_get_obj_attr` in `src/devops_cli/k8s/volume.py`).

- A control-plane node is a node whose labels hold the key `node-role.kubernetes.io/control-plane`. The check tests the presence of the key, not its value, as the placement rule in `k8s/README.md` does.
- A volume is a control-plane volume when one `matchExpressions` term of its `nodeAffinity.required.nodeSelectorTerms` has the key `kubernetes.io/hostname` and a value that names a control-plane node.
- A control-plane volume fails when its `spec.hostPath.path` is `/var/lib/rancher/k3s/storage` or a path under it. The match is on a path segment, so `/var/lib/rancher/k3s/storage-other` passes.

## Rejected alternatives

- The control-plane taint, as the way to find the node. Rejected: a person can remove the taint and the label stays. Evidence: the refine design of #3985.
- A hostname pattern for the control-plane node. Rejected: a node rename breaks the check. Evidence: the refine design of #3985.
- Failing on every path outside `/mnt/nvme-storage`. Rejected: every volume of the minikube cluster would fail, and minikube uses its own provisioner. Evidence: the refine design of #3985.
- A Prometheus alert rule. Rejected: no series reports the path of a volume, which is why #3782 split this part. Evidence: `k8s/devops/monitoring/prometheus-rules-values.yaml` reads `mountpoint=` only for `LocalPathNodeDiskHigh`, as the issue states.
- Exit code 1 on a failure. Rejected: `devops k8s doctor` exits 2 when a check fails, and the two commands must agree. Evidence: the refine design of #3985.

## The command

`devops k8s volume check [--context NAME] [--dry-run]`, in `src/devops_cli/commands/k8s/volume.py`, uses the `request-plan` dry-run class as `volume reclaim` does. A real run makes two LIST calls, for nodes and for PersistentVolumes, through `get_k8s_client`. It prints one error line for each finding, with the volume name, the node and the path, and it prints the base directory `/mnt/nvme-storage`. It exits 2 when a finding exists and 0 otherwise.

## Client and fake

The `CoreApi` protocol in `src/devops_cli/k8s/api.py` gains `list_persistent_volume`. The fake `FakeCoreV1` in `tests/support/fakes/kubernetes.py` answers it from its `pvs` dictionary and records the call, so the command tests seed volumes as the reclaim tests do.

## Tests

- `tests/k8s/test_k8s_volume_check.py` runs the pure check over captured objects: a control-plane volume under the k3s directory, a path that only shares a prefix with it, a volume under `/mnt/nvme-storage`, a worker-node volume under the k3s directory, a volume with no hostPath, a volume with no affinity, and two offending volumes.
- `tests/commands/k8s/test_k8s_volume_check.py` runs the command through `cli` and the `cluster` fixture: the dry run makes no call, a pass exits 0, and a finding exits 2 and names the volume, the node and the path.
