# local-path-volume-placement Specification

## Purpose
Where the pods that mount local-path claims run, so that their volumes bind on nodes with disk headroom and not on the control-plane node, and the warning before the disk of a node with local-path volumes reaches the kubelet's image garbage collection threshold.

## Requirements

### Requirement: A volume move refuses a move that cannot run safely
`devops k8s volume move <namespace>/<claim>` SHALL only read until every check passes. When a check fails, it SHALL raise `VolumeMoveRefusedError` (error code `K8S_VOLUME_MOVE_REFUSED`, exit code 1) that names each problem, and SHALL send no request that changes the cluster.

#### Scenario: A precondition fails
- **WHEN** the claim is `Pending`, or no pod mounts it, or its volume is on a worker node and neither `--to-node` nor `--storage-class` is given, or `--to-node` names a control-plane node or no node, or `--to-node` names the node of the volume and the move keeps the class, or the StatefulSet has `persistentVolumeClaimRetentionPolicy.whenScaled: Delete`, or a claim `<claim>-move` of an earlier move exists, or `pv-migrate` is not on `PATH`
- **THEN** the plan raises `VolumeMoveRefusedError` that names the problem, and the cluster gets no request that changes it

#### Scenario: The target class cannot hold the volume
- **WHEN** `--storage-class` names a StorageClass that does not exist, or `--to-node` names a node whose CSINode does not list the CSI driver of the class
- **THEN** the plan raises `VolumeMoveRefusedError` that names the class or the node, and the cluster gets no request that changes it

### Requirement: A volume move takes a namespace/claim reference
The command SHALL take the claim as `<namespace>/<claim>`, with a valid Kubernetes name on each side. Any other reference SHALL exit 2 and start no process.

#### Scenario: The reference is not namespace/claim
- **WHEN** the command gets `grafana`, `monitoring/grafana/extra` or `Monitoring/grafana`
- **THEN** it exits 2 and starts no process

### Requirement: A volume move picks the worker node with the most free disk
Without `--to-node`, the plan SHALL pick, from the worker nodes that are Ready and schedulable, the node with the most `node.fs.availableBytes` in the kubelet's `/api/v1/nodes/<node>/proxy/stats/summary`. With `--to-node`, the plan SHALL take that node.

#### Scenario: Two worker nodes
- **WHEN** the volume of `monitoring/grafana` is on the control-plane node and two worker nodes have 1.0 TB and 1.7 TB free
- **THEN** the plan names the worker node with 1.7 TB

### Requirement: A volume move finds its workloads and Applications in the cluster
The plan SHALL find the pods that mount the claim from the volumes of the pod specs, their Deployments or StatefulSets from the controller owner references, and the Argo CD Applications from the annotation `argocd.argoproj.io/tracking-id` on the claim and on each workload. It SHALL pause the root Applications of the setting `argocd.root_applications` (default `bootstrap`, `cluster`), in their order, and then those Applications, when their automated sync is on.

#### Scenario: The plan of a Deployment's claim
- **WHEN** the plan reads `monitoring/grafana`, which a pod of the Deployment `grafana` mounts and the Application `grafana` tracks
- **THEN** the plan names the Deployment `grafana` with one replica and the pause order `bootstrap`, `cluster`, `grafana`
- **AND** `--plan` prints the eleven steps with these names and changes nothing

### Requirement: A volume move binds the claim to the new volume
After the copy, the run SHALL set the two volumes to `Retain`, end the running syncs of the paused Applications, save the old claim to a file, delete it, delete `<claim>-move`, reserve its volume for the claim name, and make the claim again with `spec.volumeName`. The create SHALL leave out the last-applied annotation and the annotations of the volume controllers, and the run SHALL then put the saved last-applied value back.

#### Scenario: A full move
- **WHEN** a move of `monitoring/grafana` runs and every request succeeds
- **THEN** the requests that change the cluster are, in order, the three pauses, the create of `<claim>-move`, the scale to zero, the pv-migrate copy, the two `Retain` patches, the delete of the claim, the delete of `<claim>-move`, the `claimRef` patch, the create of the claim, the annotate, the scale back and the three resumes
- **AND** the claim is made with the `volumeName` of the new volume and without the last-applied annotation, and the annotate puts back the saved value

### Requirement: A volume move starts the workloads on the target node and resumes Argo CD
After the claim is bound again, the run SHALL scale the workloads back to their replicas, and make sure that each pod that mounts the claim runs. When the move keeps the class, each pod SHALL run on the target node. After a class change, the plan SHALL have refused each pod template that a node without the driver can match. The run SHALL then resume the paused Applications in reverse order, and print the old volume and the command that deletes it.

#### Scenario: The summary
- **WHEN** a move of `monitoring/grafana` succeeds
- **THEN** the command exits 0 and prints the target node and `kubectl patch pv <old-volume>` with the reclaim policy `Delete`

#### Scenario: A pod of a class change runs on another node
- **WHEN** a move to the class `longhorn` succeeds and the scheduler starts the pod of the workload on a node that is not the target node and whose CSINode lists `driver.longhorn.io`
- **THEN** the run resumes the paused Applications and the command exits 0

### Requirement: A failure after the old claim is deleted leaves Argo CD paused
A failure from the delete request of the old claim on SHALL resume no Application, and SHALL raise `VolumeMoveStrandedError` (error code `K8S_VOLUME_MOVE_STRANDED`) with the saved claim file, the paused Applications, the old and the new volume, and the steps that did not run.

#### Scenario: The claim cannot be made again
- **WHEN** the create of the claim fails after the old claim was deleted
- **THEN** no Application is resumed, and the error names the saved claim, `bootstrap`, `cluster` and the Application, and the last three steps

#### Scenario: The pod does not run on the target node
- **WHEN** the pod of the workload runs on another node after the move
- **THEN** no Application is resumed, and the error names the last two steps

### Requirement: The dry run of a volume move makes no request
`devops k8s volume move <namespace>/<claim> --dry-run` SHALL start no process, and SHALL print the requests of a move, in order, with a placeholder for each value that a read gives.

#### Scenario: A dry run
- **WHEN** `devops k8s volume move monitoring/grafana --dry-run` runs
- **THEN** no process starts, and the printed requests put the read of the namespace before the pause, the pause before the scale, the pv-migrate copy as root and with `--non-root`, each with its condition, after the scale, the delete of the claim before the `claimRef` patch, and the resume last

### Requirement: A product pod on a claim requires a node off the control plane
Each pod of a manifest of `k8s/devops/` that mounts a PersistentVolumeClaim SHALL have a required node affinity in which every node selector term holds the expression `node-role.kubernetes.io/control-plane` `DoesNotExist`.

#### Scenario: A pod on a claim
- **WHEN** a person lists the pods of namespace `devops` that mount a claim with `kubectl get pods -n devops -o json`
- **THEN** each such pod has the required node affinity
- **AND** an affinity that holds the expression only as a preference, or not in each required term, does not count

### Requirement: A volume move can change the storage class of the claim
`devops k8s volume move <namespace>/<claim> --storage-class <class>` SHALL make the claim `<claim>-move` and the claim made again with the class `<class>`. A class equal to the class of the old claim SHALL be a move that keeps the class. `--plan` SHALL print the class of the old claim and the target class.

#### Scenario: The plan of a class change
- **WHEN** the plan of `monitoring/grafana`, a `local-path` claim, runs with `--storage-class longhorn`
- **THEN** the step that makes `grafana-move` names the class `longhorn`, and the claim made again has `storageClassName: longhorn` and the `volumeName` of the new volume

#### Scenario: The dry run of a class change
- **WHEN** `devops k8s volume move monitoring/grafana --storage-class longhorn --dry-run` runs
- **THEN** no process starts, and the printed requests read the StorageClass `longhorn`, the CSIDriver of its provisioner and the CSINodes before the free disk of the nodes

### Requirement: A class change picks a node that can attach the class
With a class change and without `--to-node`, the plan SHALL pick, from the worker nodes that are Ready and schedulable and can attach a volume of the class, the node with the most `node.fs.availableBytes`. When a CSIDriver has the name of the provisioner of the class, a node SHALL attach the class only when its CSINode lists that driver. A provisioner without a CSIDriver SHALL not limit the nodes. The node of the old volume SHALL be a candidate.

#### Scenario: One worker node has the CSI driver
- **WHEN** the CSIDriver `driver.longhorn.io` exists, the class `longhorn` has that provisioner, and only the CSINode of the worker node with 1.0 TB free lists it
- **THEN** the plan names that worker node, and not the worker node with 1.7 TB free

#### Scenario: The volume is on a worker node
- **WHEN** the volume of the claim is on a worker node and `--storage-class` is given without `--to-node`
- **THEN** the plan picks a target node and does not refuse the move

### Requirement: A volume move leaves out the pods that have ended
The plan SHALL leave out a pod that mounts the claim and whose phase is `Succeeded` or `Failed`. The stop step SHALL not wait for it, and the check after the start SHALL not read it.

#### Scenario: A pod that a node shutdown ended
- **WHEN** a pod of an old ReplicaSet of the workload names the claim and has the phase `Succeeded`, next to the Running pod
- **THEN** the plan names only the Running pod, the stop step waits only for it, and the move ends

### Requirement: A volume move can change the access mode of the claim
`devops k8s volume move <namespace>/<claim> --access-mode <mode>` SHALL make `<claim>-move` and the claim made again with `accessModes: [<mode>]`. A mode equal to the access modes of the old claim SHALL be a move that keeps them, and a mode that Kubernetes does not name SHALL be refused. `--plan` SHALL print the access modes before and after the move.

#### Scenario: A claim of two Deployments becomes ReadWriteMany
- **WHEN** a move of a `local-path` claim that two Deployments mount runs with `--storage-class longhorn --access-mode ReadWriteMany`
- **THEN** the move claim and the claim made again have `accessModes: [ReadWriteMany]`, and the pods of the two Deployments can run on two storage nodes

#### Scenario: An unknown access mode
- **WHEN** the move runs with `--access-mode ReadWriteSome`
- **THEN** the plan raises `VolumeMoveRefusedError` that names the four access modes, and the cluster gets no request that changes it

### Requirement: A volume move waits for the running syncs of the paused Applications
After the pause, and again before the delete of the old claim, the run SHALL end each sync operation of a paused Application whose phase is `Running` or `Terminating`, by a patch of `status.operationState.phase` to `Terminating`, and SHALL wait up to 600 s for the phase `Failed`. An operation that still runs after the wait SHALL fail the step before the point of no return.

#### Scenario: A sync that still runs after the pause
- **WHEN** the paused Applications have a sync operation in the phase `Running`, with or without `finishedAt`
- **THEN** the run ends each of them and waits for the phase `Failed`, after the pause and again after the copy, and only then deletes the old claim

#### Scenario: A sync that does not end
- **WHEN** the wait for an ended sync operation times out and its phase is still `Running`
- **THEN** the run raises `VolumeMoveError`, undoes its steps, resumes the Applications, and does not delete the old claim

#### Scenario: A sync that ends by itself during the wait
- **WHEN** the operation ends in another phase than `Failed` before the end takes effect
- **THEN** the wait times out, the phase is no longer `Running`, and the move goes on

### Requirement: A volume move deletes the ended pods of the claim before the old claim
Right before the delete of the old claim, the run SHALL read the pods that name the claim in their volumes and have the phase `Succeeded` or `Failed`, and SHALL delete them, so that the claim protection lets the delete of the claim end.

#### Scenario: An ended pod of an old ReplicaSet
- **WHEN** a pod of an old ReplicaSet names the claim and has the phase `Succeeded`
- **THEN** the run deletes that pod after the `Retain` patches and before the old claim, and the move ends

### Requirement: A volume move can make the new claim larger
`devops k8s volume move <namespace>/<claim> --size <quantity>` SHALL make `<claim>-move` and the claim made again with that storage request. The plan SHALL refuse a size that is not a Kubernetes quantity or that is under the size of the old claim, and a size equal to it SHALL be a move that keeps the size. `--plan` SHALL print the size before and after the move.

#### Scenario: Data larger than the claim
- **WHEN** a `local-path` claim of 1Gi holds 1.2 GiB, and the move runs with `--storage-class longhorn --size 2Gi`
- **THEN** both new claims request 2Gi, the copy fits, and pv-migrate ends with exit code 0

#### Scenario: A smaller size
- **WHEN** the move of a claim of 5Gi runs with `--size 1Gi`
- **THEN** the plan raises `VolumeMoveRefusedError` that names both sizes, and the cluster gets no request that changes it

### Requirement: A volume move copies the data with pv-migrate
The run SHALL copy the old claim to `<claim>-move` with one `pv-migrate --strategies clusterip` call, with an `--id` of the form `volume-move-<8 hexadecimal digits>` and the Helm values on stdin (`--helm-values -`). The values SHALL put the rsync pod on the target node, and give the sshd pod the tolerations of the workload pod and of a cordon. After the copy, the run SHALL read the volume of `<claim>-move`.

#### Scenario: The copy of a move
- **WHEN** a move of `monitoring/grafana` to the worker node `worker-b` runs its copy, and the pod of the workload tolerates `example.com/dedicated`
- **THEN** pv-migrate gets the source `monitoring/grafana`, the destination `monitoring/grafana-move`, the strategy `clusterip` and the context, and its values put the rsync pod on `worker-b` and give the sshd pod the toleration of the workload pod and of a cordon

### Requirement: The undo of a stopped copy removes the objects of pv-migrate

When the run stops pv-migrate, by an interrupt or by the time bound, the undo SHALL run `pv-migrate cleanup <operation> --namespace <namespace> --force` before the other undo steps. When pv-migrate ends by itself, it removes its objects, and the undo SHALL not run `pv-migrate cleanup`.

#### Scenario: A stopped copy

- **WHEN** an interrupt or the time bound stops pv-migrate
- **THEN** the undo runs `pv-migrate cleanup` with the operation of the copy first, then the other undo steps

#### Scenario: A failed copy

- **WHEN** pv-migrate exits 23 after many lines of log and a `Why the clusterip strategy failed:` block
- **THEN** the undo runs no `pv-migrate cleanup`, and the error holds the reason block of the output, its last line, and the name of the file that holds the full output

### Requirement: A volume move in a namespace that enforces restricted copies without root
The plan SHALL read the label `pod-security.kubernetes.io/enforce` of the namespace. When it is `restricted`, the copy SHALL add `--non-root` and `--rsync-extra-args=--no-perms`, and the plan SHALL refuse each workload whose pod template has no `fsGroup`, and a new class whose provisioner is not a CSIDriver or whose CSIDriver has `fsGroupPolicy: None`. A move that keeps the class SHALL read the class of the old claim. `--plan` SHALL print whether pv-migrate runs as root or with `--non-root`.

#### Scenario: A move to longhorn in a restricted namespace
- **WHEN** the namespace enforces `restricted`, the Deployment sets an `fsGroup`, and the move runs with `--storage-class longhorn`, whose CSIDriver has `fsGroupPolicy: ReadWriteOnceWithFSType`
- **THEN** the pv-migrate call ends with `--non-root --rsync-extra-args=--no-perms`

#### Scenario: A workload with no fsGroup
- **WHEN** the namespace enforces `restricted` and the pod template of the Deployment has no `fsGroup`
- **THEN** the plan raises `VolumeMoveRefusedError` that names the namespace and the Deployment, and the cluster gets no request that changes it

#### Scenario: A class that gives no fsGroup
- **WHEN** the namespace enforces `restricted` and the move keeps the class `local-path`, or the CSIDriver of the new class has `fsGroupPolicy: None`
- **THEN** the plan raises `VolumeMoveRefusedError` that names the namespace and the class, and the cluster gets no request that changes it

### Requirement: A failure before the old claim is deleted undoes each step of the move
A failure before the run sends the delete of the old claim, an interrupt included, SHALL run the undo of each change of the move, the last change first, and SHALL raise `VolumeMoveError` (error code `K8S_VOLUME_MOVE_FAILED`) that names each undo step that failed. The run SHALL add each undo before it sends the change. The undo of `<claim>-move` SHALL read its volume when it runs, set the reclaim policy of that volume to `Delete`, and then delete the claim.

#### Scenario: The copy fails
- **WHEN** pv-migrate exits with an error
- **THEN** the run scales the workload back, sets the volume of `<claim>-move` to `Delete`, deletes `<claim>-move`, and resumes the Applications in reverse order, and the old claim stays

#### Scenario: A class that binds before the copy and retains its volumes
- **WHEN** the class of `<claim>-move` binds it at once and has the reclaim policy `Retain`, and the scale to zero fails
- **THEN** the undo sets the volume of `<claim>-move` to `Delete` before it deletes `<claim>-move`, so no volume of the move stays

### Requirement: A volume move refuses an Application that an ApplicationSet restores
For each Argo CD Application that the move would pause, the plan SHALL check `metadata.ownerReferences` for an `argoproj.io/v1alpha1` `ApplicationSet`. When one owns the Application and its `spec.ignoreApplicationDifferences` does not cover `/spec/syncPolicy/automated/enabled` for that Application, the plan SHALL raise `VolumeMoveRefusedError` naming the ApplicationSet and `/spec/syncPolicy`, and SHALL change nothing.

#### Scenario: Owned Application without a pause ignore
- **WHEN** `plan_volume_move` reads an Application that it would pause, owned by an `ApplicationSet` whose `spec.ignoreApplicationDifferences` holds only `/spec/source/kustomize/images`
- **THEN** the plan raises `VolumeMoveRefusedError` naming the ApplicationSet and `/spec/syncPolicy`
- **AND** the cluster gets no request that changes it

#### Scenario: ApplicationSet ignores the pause field
- **WHEN** `plan_volume_move` reads an Application that it would pause, owned by an `ApplicationSet` whose `spec.ignoreApplicationDifferences` covers `/spec/syncPolicy` or `/spec/syncPolicy/automated/enabled` for that Application
- **THEN** the plan includes the Application in `paused` and returns the move plan without refusal

#### Scenario: Application without an ApplicationSet owner
- **WHEN** `plan_volume_move` reads an Application whose `metadata.ownerReferences` holds no `ApplicationSet`
- **THEN** the plan pauses and moves the Application without reading any `ApplicationSet`

### Requirement: Undo cleans up late-bound move volumes
When `<claim>-move` holds a UID and no `spec.volumeName` at undo time, the undo SHALL delete `<claim>-move`, poll PersistentVolumes within a bounded time, and set the reclaim policy of every PersistentVolume whose `spec.claimRef.uid` matches that UID to `Delete`.

#### Scenario: Volume appears after the delete
- **WHEN** undo runs on an unbound `<claim>-move` claim and a PersistentVolume with the move claim UID appears after deleting the claim
- **THEN** undo patches `spec.persistentVolumeReclaimPolicy` of that PersistentVolume to `Delete`

#### Scenario: Late volume appears on a later read within the wait
- **WHEN** `kubectl get pv -o json` returns no matching PersistentVolume on the first read after delete and returns one within the bounded wait
- **THEN** undo polls within the bounded wait and patches that PersistentVolume to `Delete` before returning

### Requirement: Step 5 copy bound from settings
`devops k8s volume move` SHALL take the timeout of the step 5 `pv-migrate` copy from `k8s.volume_move_copy_timeout_seconds`, defaulting to `DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS` (3600 s) and rejecting zero or negative values.

#### Scenario: A raised bound reaches the pv-migrate run
- **WHEN** `k8s.volume_move_copy_timeout_seconds` is set to 7200 during a volume move
- **THEN** the `pv-migrate` subprocess receives `timeout=7200.0`

#### Scenario: Default and validation bounds
- **WHEN** `k8s.volume_move_copy_timeout_seconds` is omitted or set to `0`
- **THEN** the omitted default equals 3600 s and `0` raises a validation error naming `volume_move_copy_timeout_seconds`

### Requirement: Help names the copy timeout setting
The help of `devops k8s volume move` SHALL name `k8s.volume_move_copy_timeout_seconds`.

#### Scenario: Help of the move command
- **WHEN** a test renders the help of `devops k8s volume move`
- **THEN** the help text contains `k8s.volume_move_copy_timeout_seconds`

### Requirement: Grace-period pod deletion wait in volume move

`devops k8s volume move` SHALL read each mounting workload's `terminationGracePeriodSeconds` (default `30`) and wait at least `max(300, max_grace + 30)` seconds for pods to delete during workload stop.

#### Scenario: Slow termination grace period exceeds default wait

- **WHEN** a mounting Deployment defines `terminationGracePeriodSeconds: 660`
- **THEN** `stop_workloads` waits `690` seconds for each pod deletion and completes without timing out at `300` seconds.

### Requirement: Explicit `--allow-baseline` Pod Security window

`devops k8s volume move` SHALL accept `--allow-baseline` (default off) to temporarily label a `restricted` namespace to `baseline` after pausing and settling Argo CD, run `pv-migrate` as root, and restore `restricted` before resuming Argo CD or on rollback.

#### Scenario: Move succeeds or rolls back with `--allow-baseline` on a restricted namespace

- **WHEN** the operator passes `--allow-baseline` on a namespace enforcing Pod Security `restricted`
- **THEN** the namespace switches to `baseline` only after Argo CD pauses, `pv-migrate` runs without `--non-root`, and `restricted` is restored before Argo CD unpauses.

#### Scenario: Non-restricted namespace ignores `--allow-baseline`

- **WHEN** the operator passes `--allow-baseline` on a namespace not enforcing Pod Security `restricted`
- **THEN** no Pod Security namespace label changes occur during the move.

### Requirement: Pause namespace-tracking Application under `--allow-baseline`

When `--allow-baseline` opens a Pod Security `baseline` window on a `restricted` namespace, `plan_volume_move` SHALL also read the Argo CD tracking annotation of the `Namespace` object and include that Application in the paused Applications before relabeling and until `restricted` is restored.

#### Scenario: Separate Application manages the Namespace manifest

- **WHEN** a namespace enforcing `restricted` is tracked by Argo CD Application `base` while its claim is tracked by `devops` and `--allow-baseline` is set
- **THEN** `base` is paused and settled before `pod-security.kubernetes.io/enforce=baseline` is applied and resumed only after `restricted` is restored

#### Scenario: Move without `--allow-baseline` skips the namespace Application

- **WHEN** the same move runs without `--allow-baseline`
- **THEN** `base` is not added to the paused Applications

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

### Requirement: A failed pv-migrate copy keeps the reason block

When the pv-migrate copy of a volume move fails, the `VolumeMoveError` message SHALL hold the reason block of the output, from the `Why the <strategy> strategy <status>:` header to the line before `What the cluster reported:`, and SHALL hold the last non-empty line of the output. The message SHALL hold the block when it starts more than `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters before the end of the output.

#### Scenario: The reason block starts before the 400-character tail

- **WHEN** a failed pv-migrate output holds `Why the clusterip strategy failed:`, its reason lines and `What the cluster reported:` more than 400 characters before its end
- **THEN** the `VolumeMoveError` message holds the header, each reason line and the last line of the output

### Requirement: A failed pv-migrate copy saves its full output

When the pv-migrate copy of a volume move exits with a non-zero code, the move SHALL write the full output to a file in the move save directory, and the `VolumeMoveError` message SHALL name that file.

#### Scenario: The error names the saved output

- **WHEN** the pv-migrate copy exits with a non-zero code
- **THEN** a file in the move save directory holds the full pv-migrate output, and the `VolumeMoveError` message names that file

### Requirement: A failed pv-migrate copy without a reason block keeps the output tail

When a failed pv-migrate output has no reason block, the `VolumeMoveError` message SHALL hold the last `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters of the output.

#### Scenario: No reason block

- **WHEN** a failed pv-migrate output has no `Why the ... strategy ...:` block
- **THEN** the `VolumeMoveError` message holds the last `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters of the output

### Requirement: A failed kubectl request keeps the start of its output

When a kubectl request fails with more than `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters, the `VolumeMoveError` message SHALL hold the first `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters of the output.

#### Scenario: A kubectl failure with a long output

- **WHEN** a kubectl request fails with more than `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters
- **THEN** the `VolumeMoveError` message holds the first `DEFAULT_K8S_VOLUME_MOVE_DETAIL_CHARS` characters of the output
