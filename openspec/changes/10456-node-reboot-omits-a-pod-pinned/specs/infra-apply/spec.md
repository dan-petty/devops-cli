# Spec Delta

## MODIFIED Requirements

### Requirement: The apply names the workloads that only the node can run
Before the drain check of a disruptive host, the command SHALL read the pods of its node, the PersistentVolumeClaims, the PersistentVolumes, the Nodes and the RuntimeClasses, and name each workload of a pod that the drain evicts and that cannot start on another node: a volume that only the node can mount, or a node constraint that matches only that node. The report and the audit record of the host SHALL hold them. The apply SHALL not stop for them.

#### Scenario: A Deployment with a local volume
- **WHEN** a pod of the Deployment `apps/roadmap` on node-3 mounts a claim whose volume only node-3 can mount
- **THEN** the apply ends `ok`, prints that `apps/roadmap (Deployment)` is down during the apply of node-3, and the audit record of node-3 holds it

#### Scenario: A node selector that matches one node
- **WHEN** an offline test calls `Cluster.down_during_apply` for node-3 with a pod whose `spec.nodeSelector` matches the labels of node-3 and no other node
- **THEN** `down_during_apply` names the workload of the pod

#### Scenario: A node selector that matches two nodes
- **WHEN** an offline test calls `Cluster.down_during_apply` for node-3 with a pod whose `spec.nodeSelector` matches the labels of node-3 and node-4
- **THEN** `down_during_apply` does not name the workload of the pod

#### Scenario: Required node affinity matches one node
- **WHEN** an offline test calls `pinned_workloads` with a pod whose `spec.affinity.nodeAffinity.requiredDuringSchedulingIgnoredDuringExecution.nodeSelectorTerms` matches the labels of node-3 and no other node
- **THEN** the result names the workload of the pod

#### Scenario: Required node affinity matchFields names the node
- **WHEN** an offline test calls `pinned_workloads` with a pod whose required node affinity term has `matchFields` `metadata.name In [node-3]`
- **THEN** the result names the workload of the pod

#### Scenario: A RuntimeClass selector matches one node
- **WHEN** an offline test calls `pinned_workloads` with a pod whose `spec.runtimeClassName` names a RuntimeClass whose `scheduling.nodeSelector` matches the labels of node-3 and no other node
- **THEN** the result names the workload of the pod

#### Scenario: A DaemonSet pod with a node selector
- **WHEN** an offline test calls `pinned_workloads` with a DaemonSet pod whose node selector matches only node-3
- **THEN** the result does not name the workload of the pod

## ADDED Requirements

### Requirement: The apply reports a failed read of pinned-workload inputs
The command SHALL return one problem line with the `apply_pinned_unread` message when the read of the nodes, the RuntimeClasses, the PersistentVolumeClaims or the PersistentVolumes fails before the drain check.

#### Scenario: Node read fails
- **WHEN** an offline test calls `Cluster.down_during_apply` and the `kubectl get nodes -o json` read fails
- **THEN** the result is one line with the `apply_pinned_unread` message

#### Scenario: RuntimeClass read fails
- **WHEN** an offline test calls `Cluster.down_during_apply` and the `kubectl get runtimeclasses.node.k8s.io -o json` read fails
- **THEN** the result is one line with the `apply_pinned_unread` message
