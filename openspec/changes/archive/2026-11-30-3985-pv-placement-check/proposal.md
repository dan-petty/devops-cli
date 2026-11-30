# Proposal

## Why

Issue #3985 is split from #3782. A local-path volume of the control-plane node must sit on the NVMe base directory `/mnt/nvme-storage/k8s`. No alert or metric reports the path of a volume, because `LocalPathNodeDiskHigh` reads `mountpoint=` only and a local-path volume reports no kubelet volume stats. So a volume that the provisioner binds under `/var/lib/rancher/k3s/storage` fills the small root disk of the control-plane node unseen. This change adds a read-only check that reads the PersistentVolumes and fails on such a volume. It fits one pull request.

## What Changes

- A new read-only subcommand `devops k8s volume check` in the existing `devops k8s volume` group.
- The check lists the Node objects and the PersistentVolume objects once each. A control-plane node is a node with the label `node-role.kubernetes.io/control-plane`.
- A PersistentVolume is a control-plane volume when it has a `spec.hostPath.path` and a `kubernetes.io/hostname` node affinity term that names a control-plane node. A volume with no hostPath, no affinity, or an affinity on a worker node is ignored.
- A control-plane volume whose path is `/var/lib/rancher/k3s/storage` or under it fails the check. The command prints one line per offending volume with its name, node and path, names `/mnt/nvme-storage` as the expected base directory, and exits 2. A pass exits 0 and prints no finding.
- `--dry-run` prints the planned LIST requests and makes no API call.
- `k8s/README.md` names the command, its exit code and the base directory in Local-Path Volume Placement.

The change alters observable behavior (a command, its messages and its exit code), so it carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `local-path-volume-placement`: adds the requirements of the check.

## Impact

- Code: `src/devops_cli/k8s/volume_check.py` (new), `src/devops_cli/commands/k8s/volume.py`, `src/devops_cli/k8s/api.py` (the `CoreApi` protocol gains `list_persistent_volume`), `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/k8s/test_k8s_volume_check.py` (new), `tests/commands/k8s/test_k8s_volume_check.py` (new), `tests/support/fakes/kubernetes.py` (the fake gains `list_persistent_volume`).
- Documents: `k8s/README.md`, and the generated command reference from `devops docs generate`.
- The change adds no dependency.

## Feasibility

- The API client exposes `list_node` and the PersistentVolume read calls. This is confirmed by `src/devops_cli/k8s/api.py:21-45` at origin/main, where the protocol `CoreApi` has `list_node` and `read_persistent_volume` and no list call for PersistentVolumes. So the change adds `list_persistent_volume` to the protocol, which the SDK's `CoreV1Api.list_persistent_volume` provides.
- The refine design says the check extends an existing `PersistentVolume` model in `src/devops_cli/models/k8s.py`. That is false: `grep -n "PersistentVolume" src/devops_cli/models/k8s.py` finds no such class at origin/main. The check reads the objects by attribute or dictionary key, as `src/devops_cli/k8s/volume.py:_get_obj_attr` does, so no model is added.
- The command group `devops k8s volume` exists with the `reclaim` and `move` commands at `src/devops_cli/commands/k8s/volume.py:58` and `:290`.
- The tests run offline with `FakeCoreV1` in `tests/support/fakes/kubernetes.py`, as the reclaim tests do. No patch is added.

## Existing Tool Considered

The refine design records that kube-linter reads manifests and not live PersistentVolumes, and that Kyverno needs a controller install. Neither covers a read-only check of live volumes from the command line. The Kubernetes client that the group already uses covers the reads, so the change builds only the pure check and its command.
