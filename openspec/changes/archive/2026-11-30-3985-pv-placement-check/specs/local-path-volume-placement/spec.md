## ADDED Requirements

### Requirement: The volume check reads the control-plane volumes
The command `devops k8s volume check` SHALL read each PersistentVolume that has a `spec.hostPath.path` and a node affinity term on a node with the label `node-role.kubernetes.io/control-plane`.

#### Scenario: A volume with a hostPath and a control-plane affinity
- **WHEN** the captured PersistentVolume list holds a volume with a hostPath path and an affinity on a node that has the label `node-role.kubernetes.io/control-plane`
- **THEN** the check reports the volume by name, node and path

### Requirement: The volume check fails on the k3s storage directory
The check SHALL fail when a control-plane volume path is `/var/lib/rancher/k3s/storage` or a path under it.

#### Scenario: A control-plane volume on the root disk
- **WHEN** a control-plane volume has the path `/var/lib/rancher/k3s/storage/pvc-1_monitoring_prometheus-server`
- **THEN** the command exits 2 and its line names the volume, the node and the path

#### Scenario: A path that only shares a prefix
- **WHEN** a control-plane volume has the path `/var/lib/rancher/k3s/storage-other`
- **THEN** the check reports no finding for that volume

### Requirement: The volume check passes on the NVMe directory
The check SHALL pass when each control-plane volume path is outside `/var/lib/rancher/k3s/storage`.

#### Scenario: Every control-plane volume on the NVMe directory
- **WHEN** each control-plane volume has a path under `/mnt/nvme-storage/k8s`
- **THEN** the command exits 0 and prints no finding

### Requirement: The volume check ignores a worker volume
The check MUST ignore a volume whose node affinity names no control-plane node.

#### Scenario: A root-disk volume on a worker node
- **WHEN** a volume with a path under `/var/lib/rancher/k3s/storage` has an affinity on a node without the control-plane label
- **THEN** the command exits 0 and prints no finding

### Requirement: The volume check ignores a volume without a hostPath or an affinity
The check MUST ignore a PersistentVolume that has no `spec.hostPath.path` or no node affinity.

#### Scenario: A CSI volume on the control-plane node
- **WHEN** the captured list holds a control-plane volume with no hostPath path or no node affinity
- **THEN** the check reports no finding for that volume

### Requirement: The volume check reports each offending volume
The check SHALL print one line for each offending volume and exit 2 when at least one volume fails.

#### Scenario: Two control-plane volumes on the root disk
- **WHEN** two control-plane volumes have a path under `/var/lib/rancher/k3s/storage`
- **THEN** the output has two lines and the command exits 2

### Requirement: The volume check makes read calls only
The command SHALL make the LIST calls for nodes and for PersistentVolumes and no write call. Its `--dry-run` option SHALL print the planned LIST requests and make no call.

#### Scenario: A dry run
- **WHEN** `devops k8s volume check --dry-run` runs
- **THEN** the output names the two LIST requests and the API makes no call

### Requirement: The README names the volume check
`k8s/README.md` SHALL name `devops k8s volume check`, its exit code 2, and the base directory `/mnt/nvme-storage` in Local-Path Volume Placement.

#### Scenario: The placement section documents the check
- **WHEN** a reader opens Local-Path Volume Placement
- **THEN** the section names the command, its exit code and the NVMe base directory that it expects
