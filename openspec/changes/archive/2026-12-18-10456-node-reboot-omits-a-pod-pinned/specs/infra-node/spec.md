# Spec Delta

## ADDED Requirements

### Requirement: The node commands name the workloads that only the node can run
The `node drain`, `node restart` and `node reboot` commands SHALL name in `down_during_drain` each workload of a pod that the drain evicts and that cannot start on another node: a volume that only the node can mount, or a node constraint (`spec.nodeSelector`, required node affinity, or RuntimeClass `scheduling.nodeSelector`) that matches only that node. The report and the audit record SHALL hold them, and the command SHALL print them.

#### Scenario: A node selector that matches one node
- **WHEN** an offline test gives a pod whose `spec.nodeSelector` matches the label of node-3 only and runs `down_during_drain` for node-3
- **THEN** `down_during_drain` names the workload of the pod

#### Scenario: A node selector that matches two nodes
- **WHEN** an offline test gives a pod whose `spec.nodeSelector` matches the labels of node-3 and node-4 and runs `down_during_drain` for node-3
- **THEN** `down_during_drain` does not name the workload of the pod

#### Scenario: Required node affinity matchFields names the node
- **WHEN** an offline test calls `pinned_workloads` with a pod whose required node affinity term has `matchFields` `metadata.name In [node-3]`
- **THEN** the result names the workload of the pod

#### Scenario: A RuntimeClass selector matches one node
- **WHEN** an offline test calls `pinned_workloads` with a pod whose `spec.runtimeClassName` names a RuntimeClass whose `scheduling.nodeSelector` matches the labels of node-3 and no other node
- **THEN** the result names the workload of the pod

#### Scenario: A node-only volume still names a workload
- **WHEN** an offline test calls `pinned_workloads` with a pod that mounts a claim whose PersistentVolume has a required node affinity for node-3 alone
- **THEN** the result names the workload of the pod

#### Scenario: A DaemonSet pod with a node selector
- **WHEN** an offline test calls `pinned_workloads` with a DaemonSet pod whose node selector matches only node-3
- **THEN** the result does not name the workload of the pod

### Requirement: The node commands report a failed read of pinned-workload inputs
The `node drain`, `node restart` and `node reboot` commands SHALL return one problem line with the `apply_pinned_unread` message when the read of the nodes, the RuntimeClasses, the PersistentVolumeClaims or the PersistentVolumes fails before the drain check.

#### Scenario: Node read fails
- **WHEN** an offline test calls `Cluster.down_during_apply` and the `kubectl get nodes -o json` read fails
- **THEN** the result is one line with the `apply_pinned_unread` message

#### Scenario: RuntimeClass read fails
- **WHEN** an offline test calls `Cluster.down_during_apply` and the `kubectl get runtimeclasses.node.k8s.io -o json` read fails
- **THEN** the result is one line with the `apply_pinned_unread` message
