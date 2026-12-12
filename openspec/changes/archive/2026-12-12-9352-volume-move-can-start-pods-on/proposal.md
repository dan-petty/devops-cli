# Proposal

## Why

`devops k8s volume move <namespace>/<claim> --storage-class <class>` can start the pods of the workload on a node whose CSINode does not list the CSI driver of the new class (#9352). Kubernetes keeps such a pod off no node: VolumeBinding checks only the node affinity of the bound PersistentVolume, and the NodeVolumeLimits filter refuses the node only when the CSIDriver sets `preventPodSchedulingIfMissing: true` and the scheduler's feature gate `VolumeLimitScaling` is on. A Longhorn PersistentVolume has no node affinity, and Longhorn does not set the field, so the scheduler can put the pod on a node without the driver. The attach then fails, the pod stays in `ContainerCreating`, and the move stops at step 10, after the point of no return at step 7, with steps to do by hand.

The plan already reads the nodes that can attach the class (`_target_class`), the full pod templates (`_read_workload`) and the node objects with their labels and taints, but it compares none of them. The design decision of #7382, that the run checks only that the pods run, is what lets the failure through. This change replaces that decision with a placement check in the plan, before step 1.

## What Changes

- `plan_volume_move` compares the pod template of each workload of a class change with the nodes that cannot attach the class, when the provisioner of the class has a CSIDriver. A node counts when it is Ready, it is schedulable or the pod tolerates the taint `node.kubernetes.io/unschedulable:NoSchedule`, its CSINode does not list the driver, its labels hold each key and value of the `nodeSelector` of the template, it matches at least 1 node selector term of the required node affinity of the template when the template has one, and the pod tolerates each `NoSchedule` and `NoExecute` taint of the node.
- The plan refuses the move with one problem for each such workload. The problem names the workload, the driver, the nodes that the pod can start on and the nodes whose CSINode lists the driver, and asks for a required node affinity or a `nodeSelector` in the pod template in git that only the nodes that list the driver match. It does not name a change of the CSIDriver as the fix.
- The plan refuses a pod template whose required node affinity uses the operator `Gt` or `Lt`, or a node selector term with `matchFields`, when a Ready node whose CSINode does not list the driver matches the `nodeSelector` of the template, the node is schedulable or the pod tolerates the taint `node.kubernetes.io/unschedulable:NoSchedule`, and the pod tolerates each `NoSchedule` and `NoExecute` taint of the node. The plan does not evaluate the node selector terms of such a template. The problem names the operator or the field.
- The plan refuses the workload also when the CSIDriver sets `preventPodSchedulingIfMissing: true`: it cannot read the scheduler's feature gate, and a disabled gate would let the failure occur again.
- The check makes no new request. It uses the nodes, the workloads, the CSIDriver and the CSINodes that the plan already reads, so the kubectl reads of the plan and the request list of the dry run stay the same.
- `devops k8s volume move <namespace>/<claim> --plan` prints the same refusal and changes nothing, and the run refuses before step 1.
- `k8s/README.md` and the spec `local-path-volume-placement` describe the refusal.

The command prints a new refusal and exits 1, and the plan accepts and refuses workloads that it accepted before. A consumer observes that behavior, so the change carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `local-path-volume-placement`: four ADDED requirements, for the refusal of a pod template that a node without the driver matches, for the node selector, the node affinity and the tolerations that the check reads, for the check of each CSIDriver, and for the node affinity that the plan cannot evaluate; and one MODIFIED requirement, "A volume move starts the workloads on the target node and resumes Argo CD", because the plan now guarantees that the scheduler selects a node that lists the driver.

## Impact

- Code: `src/devops_cli/k8s/volume_move.py` (the node and workload state, the matcher, the call from `plan_volume_move`) and `src/devops_cli/lang/en/messages.py` (two problems).
- Tests: `tests/k8s/test_k8s_volume_move.py`.
- Documents: `k8s/README.md` (the steps and Change the class of a volume), and `docs/commands/k8s.md` when `devops docs generate` changes it.
- No change to `src/devops_cli/commands/k8s/volume.py`: `_plan_or_exit` prints each problem and exits 1 already.
- No dependency and no manifest.

## Feasibility

- Read at `origin/main`: `_target_class` (`src/devops_cli/k8s/volume_move.py:721-747`) reads the StorageClass, the CSIDriver of its provisioner and the CSINodes (`:736`), and keeps the nodes that list the driver. `_named_target_problem` (`:785`) and `_target` (`:818`) use that set only to pick the copy node.
- `_read_workload` (`:643-662`) reads the whole workload object (`:644`) and keeps only the `fsGroup` and the grace period. `plan_volume_move` reads each node object with `get nodes -o json` (`:962`), and `_node_of` (`:540-551`) drops the labels and the taints.
- `start_workloads` (`:1465-1494`) accepts a pod on each node after a class change (`:1484`), and the step text says "The scheduler selects their nodes." (`describe_volume_move`, `:1109`, and `src/devops_cli/lang/en/messages.py:1210-1212`).
- `_dry_run_class_reads` (`:1637-1660`) lists the three class reads, and `_dry_run_reads` (`:1698`) the node read.
- The archived design of #7382 says: "The run checks only that the pods run. [...] A pod that cannot reach the new volume does not get to `Running`, so the check still finds a failed start." (`openspec/changes/archive/2026-11-27-7382-volume-move-storage-class/design.md:9`). That check runs at step 10, after the delete of the old claim at step 7.
- The documents do not name the risk: `k8s/README.md:168` and `:182`, and `openspec/specs/local-path-volume-placement/spec.md:50` with the scenario "A pod of a class change runs on another node" (`:56`).
- The kubernetes Python client 37.0.3 has no matcher for a pod template: `pkgutil.iter_modules(kubernetes.utils.__path__)` gives 9 modules (`create_from_yaml`, `quantity`, `duration`, the retry modules and the metrics modules), and none reads a node selector, a node affinity or a toleration.
- A review agent ran the census on 2026-12-11 (k3s v1.37.3): 2 of 5 CSINodes do not list `driver.longhorn.io`. Both nodes are Ready and schedulable, have no taints and have the label `kubernetes.io/os=linux`. Neither has `node.longhorn.io/create-default-disk`, and the CSIDriver has `preventPodSchedulingIfMissing: false`.
- The change adds a guard over a set. The set is the nodes whose CSINode does not list the driver of the new class, and the pod templates of the workloads of a class-change move that can start on one. The census of 2026-12-11 gives 2, the same count as the issue, which also reports 1 workload of a scratch move whose template had no placement rule. The census command is the verification of task 1.1, `kubectl get csinodes -o json | jq -r '[.items[]? | select([.spec.drivers[]?.name] | index("driver.longhorn.io") | not)] | length'`. Each node that it names is restricted: the plan refuses a pod template that can match it, and the move then needs a node constraint in git. No member is removed or allowlisted. The census of the run of this change is unverified: its checkout reached no cluster.

## Existing Tool Considered

No open tool covers the need. The kubernetes Python client 37.0.3 is a REST client: its `utils` package has no scheduling helper (the module list above). The Go helper that the scheduler uses, `k8s.io/component-helpers/scheduling/corev1/nodeaffinity`, is not reachable from Python. kubernetes-sigs/kube-scheduler-simulator (Apache-2.0, last activity 2025-09-21) simulates a scheduler as a separate service: it needs an install and the objects of the cluster, and the plan makes no request. The alternatives check of the issue records the verdict `none`, with no tool.

The change builds the middle check in `src/devops_cli/k8s/volume_move.py`: about 50 lines and their tests, about 120k tokens and 1.5 hours, as #9352 states. The full matcher (also `Gt`, `Lt` and `matchFields` on `metadata.name`) costs about 30 more lines and 0.5 hours, and the middle check refuses the rare template that it cannot evaluate, so it does not let the failure through. The change deletes no internal code: it replaces the decision of #7382 with the check, and the run keeps the check that the pods run.

This change fits one pull request.

## Dependencies

None.
