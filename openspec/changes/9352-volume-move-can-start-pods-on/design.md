# Design

## Context

See `proposal.md` (Why) for the failure and its evidence. The plan already makes each read that the check needs, and it drops the data that the check compares:

- `plan_volume_move` reads each node object (`src/devops_cli/k8s/volume_move.py:962`), and `_node_of` (`:540-551`) keeps only the name, the hostname, the control-plane flag and whether the node is available. The labels and the taints of the node go away.
- `_read_workload` (`:643-662`) reads the whole workload object (`:644`) and keeps only the `fsGroup` and the grace period of the pod template.
- `_target_class` (`:721-747`) reads the StorageClass, the CSIDriver of its provisioner and the CSINodes (`:736`), and returns `_TargetClass.nodes`, the names of the nodes whose CSINode lists the driver, or `None` when the provisioner is not a CSI driver. The plan uses that set only to pick the copy node (`_named_target_problem`, `:785`, and `_target`, `:818`).
- The run accepts a pod on each node after a class change (`start_workloads`, `:1480-1487`), and the step text says "The scheduler selects their nodes." (`describe_volume_move`, `:1109`, and `src/devops_cli/lang/en/messages.py:1210-1212`).

The design decision of #7382 (`openspec/changes/archive/2026-11-27-7382-volume-move-storage-class/design.md:9`) says that the run checks only that the pods run. That check runs at step 10, after the delete of the old claim at step 7, so it cannot prevent the failure. This design replaces it.

## Goals / Non-Goals

**Goals:**

- Refuse, before step 1, each workload whose pod template lets the scheduler use a Ready node whose CSINode does not list the driver of the new class.
- Name the workload, the driver, the nodes that the pod can use, the nodes that list the driver and the fix in git, in one problem for each workload.
- Accept the templates that only the nodes with the driver match, and the templates whose taints keep the pod off each node without the driver.
- Make no new request: the kubectl reads of the plan and the request list of the dry run stay the same.

**Non-Goals:**

- The full matcher of Kubernetes: the operators `Gt` and `Lt`, and `matchFields`. A template that uses one is refused with a problem that names it when it has a candidate node (Decision 3).
- A change of the CSIDriver, a live patch of `preventPodSchedulingIfMissing`, or a read of the scheduler's feature gates.
- A second check at step 10, a new option, or a read of the CSI plugin DaemonSet.
- A new requirement for a cluster setting: the issue says a setting of the cluster is not sufficient, because the node affinity of the old `local-path` volume held the pod on its node, and the new Longhorn volume has none.

## Decisions

### 1. The check runs in `plan_volume_move`, not in the run

The plan is the last step before the first change, and `--plan` prints the same refusal. The call goes after the target problem and before the non-root problems of `plan_volume_move`, so the refusal holds the placement problem next to the other problems of the same plan:

```python
    if isinstance(target, str):
        problems.append(target)
    if isinstance(new_class, _TargetClass):
        problems += _placement_problems(states, nodes.values(), new_class)
```

`new_class.nodes` is `None` when the provisioner is not a CSI driver, so the check does not run then. It is empty when no node lists the driver, and `_target` already refuses that move (`volume_move_no_target_for_class`, `:824`). The check then reports only the template that it cannot evaluate, and the no-driver problem stays out, because the message would name no node.

### 2. `_Node` and `_WorkloadState` keep the data of the comparison

- `_Node` gains `ready: bool = False`, `labels: tuple[tuple[str, str], ...] = ()` and `taints: tuple[tuple[str, str, str], ...] = ()`, the key, the value and the effect of each taint. `_node_of` fills `ready` from the `Ready` condition that it reads for `available`, and the other two fields from `metadata.labels` and `spec.taints`, and keeps them empty when the node has none. `available` stays: a node is available when it is Ready and not cordoned.
- `_WorkloadState` gains `node_selector: tuple[tuple[str, str], ...] = ()`, `required_terms: tuple[dict[str, Any], ...] = ()` and `tolerations: tuple[dict[str, Any], ...] = ()`. `_read_workload` fills them from `spec.template.spec.nodeSelector`, `spec.template.spec.affinity.nodeAffinity.requiredDuringSchedulingIgnoredDuringExecution.nodeSelectorTerms` and `spec.template.spec.tolerations`.

Both are frozen dataclasses, and the new fields come after the existing ones with a default, so no other constructor changes.

### 3. The matcher reads the four operators that the issue names

Two module-level tables sit beside the matcher, in `volume_move.py`, because only that module reads them:

```python
# The operators of a node selector term that the plan can evaluate. Kubernetes also has Gt and
# Lt, and a term can hold matchFields; the plan refuses a template that uses one of them.
_SUPPORTED_NODE_SELECTOR_OPERATORS = ("In", "NotIn", "Exists", "DoesNotExist")
# The taint effects that keep a pod off a node. PreferNoSchedule only prefers another node.
_BLOCKING_TAINT_EFFECTS = ("NoSchedule", "NoExecute")
```

The pure helpers, each with one responsibility:

- `_expression_matches(expression: dict[str, Any], labels: dict[str, str]) -> bool`: `In` is true when the key is present and its value is in `values`; `NotIn` when the key is absent or its value is not in `values`; `Exists` when the key is present; `DoesNotExist` when the key is absent. This is the rule of the Kubernetes node affinity helper.
- `_term_matches(term: dict[str, Any], labels: dict[str, str]) -> bool`: true when each entry of `matchExpressions` matches and the term holds at least one entry. Kubernetes matches no node with a null or empty term, and a term with `matchFields` never reaches this helper because the plan refuses it first.
- `_template_matches(state: _WorkloadState, node: _Node) -> bool`: true when each key and value of `node_selector` is a label of the node, and the template has no required node affinity or at least 1 of its terms matches the labels of the node.
- `_tolerates(toleration: dict[str, Any], taint: tuple[str, str, str]) -> bool`: true when the key of the toleration is the key of the taint, or the toleration holds the operator `Exists` with no key; and the operator is `Exists`, or the operator is `Equal` (the default) and the value of the toleration is the value of the taint; and the effect of the toleration is empty or the effect of the taint. A toleration with another operator tolerates the taint, so the node stays in the check.
- `_blocks(state: _WorkloadState, node: _Node) -> bool`: true when a taint of the node has an effect of `_BLOCKING_TAINT_EFFECTS` and no toleration of the template tolerates it.
- `_can_use(state: _WorkloadState, node: _Node) -> bool`: true when `node.available`, or when `node.ready` and a toleration of the template tolerates the taint of a cordon, the key `CONST_K8S_UNSCHEDULABLE_TAINT` (`src/devops_cli/config/constants.py:4930`) with the effect `NoSchedule`. The scheduler lets such a pod start on a cordoned node, so a node counts when it is Ready, and it is schedulable or the template tolerates that taint.
- `_unsupported_operator(state: _WorkloadState) -> str | None`: the first operator or field that the plan cannot evaluate, `Gt` or `Lt` from a `matchExpressions` entry, or `matchFields` from a term that holds one.
- `_placement_problems(states, nodes, target_class) -> list[str]`: The candidates of a state are the nodes that the class cannot attach and that `_can_use` accepts (the nodes with `node.available`, and the Ready, cordoned nodes whose cordon the template tolerates), whose labels hold the `nodeSelector` of the template and whose taints do not block the pod. A state with no candidate gets no problem. Else, a template with an unsupported operator gets the operator problem, and another template gets the no-driver problem when `target_class.nodes` is not empty and the template has no required node affinity or a candidate matches 1 of its terms. The problems come in the order of `states`.

### 4. Two messages, in the voice of the other refusals

`src/devops_cli/lang/en/messages.py` gains two entries beside `volume_move_target_no_driver`:

```python
    volume_move_placement_no_driver: str = (
        "The pod template of {workload} can start on {nodes}, whose CSINode does not list the "
        "driver {driver} of StorageClass {storage_class}. Only these nodes list the driver: "
        "{driver_nodes}. Add a required node affinity or a nodeSelector to the pod template of "
        "{workload} in git that only these nodes match, and run the move again."
    )
    volume_move_placement_operator: str = (
        "The required node affinity of the pod template of {workload} uses {operator}, which the "
        "plan cannot evaluate. Use the operators In, NotIn, Exists and DoesNotExist, or a "
        "nodeSelector, so that the plan can check where the pods of {workload} can start."
    )
```

`_placement_problems` fills the fields with `workload=state.workload.ref` (such as `deployment/grafana`), `driver=target_class.driver`, `storage_class=target_class.name`, the offending node names joined with `", "` in sorted order, and `target_class.nodes` joined in sorted order, so the text of a problem is the same on each run. `{operator}` holds `Gt`, `Lt` or `matchFields`. The no-driver problem names no node of the driver set when that set is empty: the check then reports only the template that it cannot evaluate, and `_target` refuses the move.

### 5. The plan does not read `preventPodSchedulingIfMissing`

`_target_class` keeps its reads. It reads `spec.fsGroupPolicy` of the CSIDriver and nothing else, so the check cannot skip a driver that sets the field. The field does not prevent the failure on a cluster whose scheduler has the feature gate `VolumeLimitScaling` off, and the plan cannot read that gate.

### 6. The run does not change

`start_workloads` keeps its check that the pods run, and its acceptance of each node after a class change. The plan now guarantees that each node that the template admits lists the driver. A second check at step 10 would run after the point of no return, and it would report a state that the operator must repair by hand. The `start_workloads` comment at `:1480-1481` states the guarantee that the plan gives, and the module docstring of `volume_move.py` names the placement check among the checks of the plan.

### 7. The test fixture shows the homelab layout

The fake cluster of `tests/k8s/test_k8s_volume_move.py` gains the data that the check reads:

- `_node` takes `labels` and `taints` and adds them to the node object, and `Cluster` gets `node_labels: dict[str, dict[str, str]]` and `node_taints: dict[str, list[dict[str, Any]]]`, which `_nodes` passes. `_node` also takes `ready: bool = True` and `unschedulable: bool = False`, and `Cluster` gets `nodes_not_ready: frozenset[str] = frozenset()` and `nodes_cordoned: frozenset[str] = frozenset()`, for the cases of a node that is not Ready or that is cordoned. The default labels only `worker-a` with `node.longhorn.io/create-default-disk=true`, as the homelab labels only its storage nodes, and the default taints are empty.
- The default pod template of `_workload` gets the required node affinity `node.longhorn.io/create-default-disk In [true]`, so the existing class-change tests keep their results. `Cluster` gets `node_selector: dict[str, str] | None = None`, `node_affinity_terms: list[dict[str, Any]] | None` with that term as its default, and `tolerations: list[dict[str, Any]] = []`, and `_workload` writes each one into the pod spec when it is set. The new tests set the field to `None`, replace the term with another operator, or add a toleration.
- `Cluster` gets `csi_driver_prevents_scheduling: frozenset[str] = frozenset()`, and `_get_csi_driver` adds `preventPodSchedulingIfMissing: true` to the `spec` of a driver in that set. `csi_drivers` keeps its type, `dict[str, str]` of the driver to its `fsGroupPolicy`, because the other tests set it.
- The precondition `_no_worker_has_the_driver` removes the label of each worker node, so the refusal holds only the target problem that it asserts today.
- `test_a_pod_of_a_class_change_can_run_on_another_node` gives `worker-b` the driver and the label and passes `to_node=worker-a`, so the target stays `worker-a` and the pod runs on a node that lists the driver.

## Risks / Trade-offs

- **A template that the plan cannot evaluate is refused when it has a candidate node.** An operator whose template uses `Gt`, `Lt` or `matchFields` cannot run the move until the template changes, unless the `nodeSelector`, the taints and the cordons keep the pod off each node without the driver. → The problem names the operator and the operators that the plan reads.
- **The plan reads the cluster at one time.** A node that joins the cluster between the plan and the start of the pod, or a CSINode that a driver registers later, is not in the check. → The plan and the run read the cluster in one command, and the issue's failure needs a node without the driver that exists when the plan runs. A later node is a cluster change, not a move.
- **A missing CSINode counts as a node without the driver.** → Correct: the node lists no driver. The plan refuses a template that can match it, and the operator adds the constraint or the driver.
- **The message can be long on a cluster with many nodes.** → The nodes are joined in sorted order, and the check names the fix, not the plan's data.

## Rejected alternatives

- **A smaller check: refuse only a template with no `nodeSelector` and no required node affinity.** The evidence rejects it: on the homelab both nodes without the driver have the label `kubernetes.io/os=linux`, and many charts set the `nodeSelector` `kubernetes.io/os: linux`, so the smaller check accepts a template that the failure reaches (issue #9352, Proposed fix). It also ignores taints, so it refuses a template when each node without the driver has a `NoSchedule` taint that the pod does not tolerate.
- **The full matcher, with `Gt`, `Lt` and `matchFields` on `metadata.name`.** It costs about 30 more lines and 0.5 hours (issue #9352, Proposed fix) for templates that the middle check refuses with a named operator. The refusal keeps the failure from happening, and the operator has a fix in git.
- **The check at step 10, in `start_workloads` (`src/devops_cli/k8s/volume_move.py:1465-1494`).** Step 10 runs after the delete of the old claim at step 7 (`describe_volume_move`, `:1104`), so a refusal there leaves the move past the point of no return: the error is `VolumeMoveStrandedError` with steps to do by hand (`_MoveRun.failure`, `:1535-1546`).
- **A read of the CSI plugin DaemonSet to name the fix.** It adds a request to the plan, and the request list of the dry run (`_dry_run_reads`, `:1683-1748`) must stay the same. The plan also cannot derive the namespace of the plugin from the StorageClass.
- **A skip of the check when the CSIDriver sets `preventPodSchedulingIfMissing: true`.** The scheduler obeys the field only with the feature gate `VolumeLimitScaling` on: alpha and off by default in v1.35 and v1.36, beta from v1.37, and an operator can turn it off (issue #9352, Proposed fix). Longhorn's `NewCSIDriverObject` does not set the field, and its `deploy` function creates the CSIDriver again at each upgrade, so a live patch does not stay.

## Open Questions

None. The check reads the four operators, refuses the others with a named operator, and changes no other behavior of the move.
