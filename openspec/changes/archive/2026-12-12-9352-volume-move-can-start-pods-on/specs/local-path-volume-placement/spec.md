## MODIFIED Requirements

### Requirement: A volume move starts the workloads on the target node and resumes Argo CD
After the claim is bound again, the run SHALL scale the workloads back to their replicas, and make sure that each pod that mounts the claim runs. When the move keeps the class, each pod SHALL run on the target node. After a class change, the plan SHALL have refused each pod template that a node without the driver can match. The run SHALL then resume the paused Applications in reverse order, and print the old volume and the command that deletes it.

#### Scenario: The summary
- **WHEN** a move of `monitoring/grafana` succeeds
- **THEN** the command exits 0 and prints the target node and `kubectl patch pv <old-volume>` with the reclaim policy `Delete`

#### Scenario: A pod of a class change runs on another node
- **WHEN** a move to the class `longhorn` succeeds and the scheduler starts the pod of the workload on a node that is not the target node and whose CSINode lists `driver.longhorn.io`
- **THEN** the run resumes the paused Applications and the command exits 0

## ADDED Requirements

### Requirement: A class change refuses a pod template that a node without the driver matches
With a class change whose provisioner has a CSIDriver, `plan_volume_move` SHALL refuse a workload when a node that the pod can use and whose CSINode does not list the driver matches the pod template. The problem SHALL name the workload, the driver, the nodes that the pod can start on, the nodes that list the driver, and the required node affinity or `nodeSelector` in git that only the latter match.

#### Scenario: A pod template with no placement rule and a schedulable node without the driver
- **WHEN** the plan runs for the class `longhorn`, whose CSIDriver is `driver.longhorn.io`, the CSINode of the Ready, schedulable node `worker-b` does not list that driver, and the pod template of `deployment/grafana` has no `nodeSelector` and no required node affinity
- **THEN** the plan raises `VolumeMoveRefusedError` with one problem that names `deployment/grafana`, `driver.longhorn.io`, `worker-b` and each node whose CSINode lists the driver, and that asks for a required node affinity or a `nodeSelector` in the pod template in git

#### Scenario: A `kubernetes.io/os: linux` nodeSelector that a node without the driver also matches
- **WHEN** the pod template of `deployment/grafana` sets the `nodeSelector` `kubernetes.io/os: linux`, and the Ready, schedulable node `worker-b` has the label `kubernetes.io/os=linux` and a CSINode that does not list the driver
- **THEN** the plan raises `VolumeMoveRefusedError` for `deployment/grafana`

#### Scenario: A node without the driver that is not Ready or that is cordoned
- **WHEN** the pod template has no `nodeSelector` and no required node affinity, and the only node whose CSINode does not list the driver is not Ready, or has `spec.unschedulable: true` and the pod template does not tolerate the taint `node.kubernetes.io/unschedulable:NoSchedule`
- **THEN** the plan returns the plan of the move with no problem of the placement check

#### Scenario: A cordoned node without the driver whose cordon the pod tolerates
- **WHEN** the only node whose CSINode does not list the driver is Ready and has `spec.unschedulable: true`, and the pod template has no `nodeSelector`, no required node affinity and a toleration with the operator `Exists` and no key
- **THEN** the plan raises `VolumeMoveRefusedError` for the workload

#### Scenario: The dry run of a class change makes the same requests
- **WHEN** `dry_run_volume_move` runs for a class change
- **THEN** its request list equals the request list of a class change before the placement check, with no new request

#### Scenario: The plan of a class change makes the same reads
- **WHEN** `plan_volume_move` runs for a class change
- **THEN** it sends the same kubectl reads, in the same order, as before the placement check

#### Scenario: The plan command of a workload that can start on a node without the driver
- **WHEN** `devops k8s volume move monitoring/grafana --storage-class longhorn --plan` runs for a pod template that has no placement rule, and a Ready, schedulable node whose taints the pod tolerates has a CSINode without the driver
- **THEN** the command prints the problem and exits 1, and the cluster gets no request that changes it

### Requirement: The placement check reads the node selector, the required node affinity and the tolerations
The check SHALL match each key and value of the `nodeSelector` of the pod template against the labels of the node, and SHALL match at least 1 node selector term of its required node affinity with the operators `In`, `NotIn`, `Exists` and `DoesNotExist`. A node SHALL count as a node that the pod can use when it is Ready, it is schedulable or the pod tolerates the taint `node.kubernetes.io/unschedulable:NoSchedule`, and the pod tolerates each of its `NoSchedule` and `NoExecute` taints.

#### Scenario: A required node affinity with each supported operator
- **WHEN** the required node affinity has 1 node selector term with 1 expression: `node.longhorn.io/create-default-disk` `In` `[true]`, `example.com/zone` `NotIn` `[b]`, `example.com/longhorn` `Exists` or `example.com/zone` `DoesNotExist`, and each node whose CSINode does not list the driver has the label `example.com/zone=b` and no `example.com/longhorn` label
- **THEN** the plan returns the plan of the move with no problem of the placement check for each operator

#### Scenario: A NotIn expression that a node without the label matches
- **WHEN** the required node affinity has 1 term with the expression `example.com/zone` `NotIn` `[b]`, and a Ready, schedulable node whose CSINode does not list the driver has no `example.com/zone` label
- **THEN** the plan raises `VolumeMoveRefusedError` for the workload

#### Scenario: A required node affinity that a node without the driver matches, with each supported operator
- **WHEN** the required node affinity has 1 node selector term with 1 expression: `example.com/zone` `In` `[b]`, `example.com/zone` `NotIn` `[a]`, `example.com/zone` `Exists` or `example.com/longhorn` `DoesNotExist`, and a Ready, schedulable node whose CSINode does not list the driver has the label `example.com/zone=b`, no `example.com/longhorn` label and no taint
- **THEN** the plan raises `VolumeMoveRefusedError` for the workload for each operator

#### Scenario: A nodeSelector that only the nodes with the driver match
- **WHEN** the pod template sets the `nodeSelector` `node.longhorn.io/create-default-disk: "true"` and has no required node affinity, and each node whose CSINode does not list the driver lacks that label
- **THEN** the plan returns the plan of the move with no problem of the placement check

#### Scenario: Each node without the driver has a NoSchedule taint that the pod does not tolerate
- **WHEN** the pod template has no `nodeSelector` and no required node affinity, and each Ready, schedulable node whose CSINode does not list the driver has a `NoSchedule` taint that the tolerations of the pod template do not tolerate
- **THEN** the plan returns the plan of the move with no problem of the placement check

### Requirement: A class change keeps the placement check for each CSI driver
The plan SHALL run the placement check for each CSIDriver, also when the CSIDriver sets `preventPodSchedulingIfMissing: true`, and SHALL read no scheduler feature gate. A provisioner without a CSIDriver SHALL not limit the nodes, and the check SHALL not run for it.

#### Scenario: A CSIDriver with `preventPodSchedulingIfMissing: true`
- **WHEN** the CSIDriver of the class sets `preventPodSchedulingIfMissing: true`, the CSINode of the Ready, schedulable node `worker-b` does not list the driver, and the pod template has no `nodeSelector` and no required node affinity
- **THEN** the plan raises `VolumeMoveRefusedError` for the workload

#### Scenario: A class without a CSIDriver
- **WHEN** the class `nfs` has the provisioner `example.com/nfs` and no CSIDriver has that name, and a node whose CSINode lists no driver is Ready and schedulable
- **THEN** the plan returns the plan of the move with no problem of the placement check

### Requirement: A class change refuses a node affinity that the plan cannot evaluate
With a class change whose provisioner has a CSIDriver, when a node that the pod can use and whose CSINode does not list the driver matches the `nodeSelector` of the pod template, `plan_volume_move` SHALL refuse a pod template whose required node affinity uses the operator `Gt` or `Lt`, or a node selector term with `matchFields`, and the problem SHALL name the operator or `matchFields`.

#### Scenario: A required node affinity with `Gt`
- **WHEN** a node selector term of the required node affinity of the pod template uses the operator `Gt`, the pod template has no `nodeSelector`, and the Ready, schedulable node `worker-b` has no taint and a CSINode that does not list the driver
- **THEN** the plan raises `VolumeMoveRefusedError` whose problem names `Gt`

#### Scenario: A required node affinity with `Lt`
- **WHEN** a node selector term of the required node affinity of the pod template uses the operator `Lt`, the pod template has no `nodeSelector`, and the Ready, schedulable node `worker-b` has no taint and a CSINode that does not list the driver
- **THEN** the plan raises `VolumeMoveRefusedError` whose problem names `Lt`

#### Scenario: A required node affinity with `matchFields`
- **WHEN** a node selector term of the required node affinity of the pod template has an entry of `matchFields`, the pod template has no `nodeSelector`, and the Ready, schedulable node `worker-b` has no taint and a CSINode that does not list the driver
- **THEN** the plan raises `VolumeMoveRefusedError` whose problem names `matchFields`

#### Scenario: A required node affinity with `Gt` and no node without the driver that the pod can use
- **WHEN** a node selector term of the required node affinity of the pod template uses the operator `Gt`, and each Ready, schedulable node whose CSINode does not list the driver has a `NoSchedule` taint that the pod does not tolerate
- **THEN** the plan returns the plan of the move with no problem of the placement check
