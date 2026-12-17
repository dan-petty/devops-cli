# Design

## Context

See `proposal.md` - Why. `pinned_workloads` in `src/devops_cli/infra/nodes.py:227-255` takes the pods, claims, volumes and the target node. It builds the set of pinned volumes with `is_pinned` (`src/devops_cli/infra/nodes.py:196-207`), maps claims to volumes, and adds the workload of each pod that `is_evicted` admits (`src/devops_cli/infra/nodes.py:261-270`) and that mounts a claim bound to a pinned volume. `Cluster.down_during_apply` (`src/devops_cli/infra/nodes.py:471-485`) reads `CLAIMS_ARGS` and `VOLUMES_ARGS` through `_kubectl` (`src/devops_cli/infra/nodes.py:369-383`). Both `devops infra apply` (`src/devops_cli/infra/apply.py:744`) and `devops infra node` (`src/devops_cli/infra/node_run.py:330`) call it. The node report puts the result in `down_during_drain` (`src/devops_cli/infra/node_run.py:294`).

The output schema for the two new reads comes from the Kubernetes v1 API. The first test uses the shape of these samples:

Sample source: https://kubernetes.io/docs/reference/kubernetes-api/cluster-resources/node-v1/ and https://kubernetes.io/docs/reference/kubernetes-api/cluster-resources/runtime-class-v1/

```json
{"metadata": {"name": "node-3", "labels": {"node-restriction.kubernetes.io/gvisor": "true"}}}
```

```json
{
  "apiVersion": "node.k8s.io/v1",
  "kind": "RuntimeClass",
  "metadata": {"name": "gvisor"},
  "scheduling": {"nodeSelector": {"node-restriction.kubernetes.io/gvisor": "true"}}
}
```

## Goals / Non-Goals

**Goals:**

- Name a workload in `down_during_apply` and `down_during_drain` when its pod is pinned to the target node by `spec.nodeSelector`, required node affinity (`matchExpressions` or `matchFields` `metadata.name`), or the `scheduling.nodeSelector` of its RuntimeClass, and no other node matches its combined constraints.
- Keep volume pinning and the existing eviction filter.
- Report a failed read of the nodes or RuntimeClasses with the existing `apply_pinned_unread` line.

**Non-Goals:**

- Consider cordon, taints, tolerations, resources, inter-pod affinity, topology spread or preferred node affinity. The issue names node labels and the acceptance criteria name the label of one node only.
- Change the dry run, which starts no process and reads no pod (`src/devops_cli/commands/infra.py:523-525`).
- Change `devops infra apply` or `devops infra node` options or add a new dependency.

## Decisions

### D1: Evaluate combined constraints against every node label set

Add a pure function `selector_pinned(pod, nodes, runtimeclasses, node) -> bool` in `src/devops_cli/infra/nodes.py`. It reads the pod's constraints, evaluates them against every node object from `kubectl get nodes -o json`, and returns true only when the pod has at least one constraint and the set of matching node names is exactly `{node}`.

The constraints are:

- `spec.nodeSelector`: every key and value must equal the node label.
- `spec.affinity.nodeAffinity.requiredDuringSchedulingIgnoredDuringExecution.nodeSelectorTerms`: when present and non-empty, at least one term matches. A term matches when every `matchExpressions` item matches the node labels and every `matchFields` item matches `metadata.name` (the only field Kubernetes documents for node affinity). An empty term matches no node.
- The RuntimeClass named by `spec.runtimeClassName`: its `scheduling.nodeSelector` requires every key and value on the node, merged with the pod's own `nodeSelector`. A missing `runtimeClassName`, a missing RuntimeClass object, or an empty `scheduling.nodeSelector` adds no constraint.

The operators are the Kubernetes node selector operators `In`, `NotIn`, `Exists`, `DoesNotExist`, `Gt` and `Lt` (`https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/`). `In` requires the value in the list; `NotIn` is true when the value is absent or not in the list; `Exists` and `DoesNotExist` test presence; `Gt` and `Lt` parse the node value and the single requirement value as integers and match only when both parse. An unknown operator or a `matchFields` key other than `metadata.name` matches no node, so the function makes no false claim that a pod is pinned. `Gt` and `Lt` with a non-integer value match no node, as Kubernetes fails to schedule such a pod.

This keeps the list independent of transient cordon, taint and resource state and answers the issue's case where one node has a label.

### D2: Extend `pinned_workloads` and keep the existing filters

Change the signature to:

```python
def pinned_workloads(
    pods: Iterable[Mapping[str, Any]],
    claims: Iterable[Mapping[str, Any]],
    volumes: Iterable[Mapping[str, Any]],
    nodes: Iterable[Mapping[str, Any]],
    runtimeclasses: Iterable[Mapping[str, Any]],
    node: str,
) -> tuple[str, ...]:
```

Keep the volume calculation and the `is_evicted` check in one loop. For each pod that `is_evicted` admits, add `workload(pod)` when the pod mounts a claim bound to a pinned volume or when `selector_pinned` is true. Return the sorted unique tuple as now. Keep `is_pinned` and `is_evicted` unchanged.

### D3: Read the nodes and RuntimeClasses in `Cluster.down_during_apply`

Add `RUNTIMECLASSES_ARGS: Final[tuple[str, ...]] = ("get", "runtimeclasses.node.k8s.io", "-o", "json")` beside `CLAIMS_ARGS` and `VOLUMES_ARGS` (`src/devops_cli/infra/nodes.py:147-148`) and export it in `__all__`. `Cluster.down_during_apply` reads `CLAIMS_ARGS`, `VOLUMES_ARGS`, `GET_NODES_ARGS` and `RUNTIMECLASSES_ARGS` with `_kubectl`. If any read has a `problem`, return the existing one-line `(MESSAGES.infra.apply_pinned_unread.format(problem=problem),)`. Otherwise pass the four item lists to `pinned_workloads`. This reuses the read seam and the failure line that the method already uses.

### D4: Update the wording that names the reason

The down lines `apply_down` and `node_down` (`src/devops_cli/lang/en/messages.py:1752-1756`, `:1804-1806`) say "because only its node can mount their volumes". Change that clause to "because only its node can run them", which is true for a volume-pinned pod and for a selector-pinned pod. Update the `down_during_apply` and `down_during_drain` descriptions in `src/devops_cli/models/infra.py:333-338`, `:457-462`, the module docstring of `src/devops_cli/infra/nodes.py:16-20`, and the node description in `src/devops_cli/infra/node_run.py:18`. Update the message assertion in `tests/commands/test_infra_apply.py:525-528`.

### D5: Test the fake cluster and the pure evaluator offline

Extend `FakeCluster` in `tests/support/infra.py` with a `runtimeclasses` mapping, an `extra_pods` mapping from node name to pod objects, and a set of resource kinds whose reads fail, so `Cluster.down_during_apply` can be tested with `kubectl get nodes` and `kubectl get runtimeclasses.node.k8s.io` failing independently. Test the pure `pinned_workloads` and `selector_pinned` functions in `tests/infra/test_nodes.py` with the sample shapes above for every acceptance criterion, and add command-level tests in `tests/commands/test_infra_apply.py` and `tests/commands/test_infra_node.py` for the reported list.

## Rejected alternatives

- **Use `kube-scheduler-simulator` or `cluster-capacity`.** The alternatives check in #10456 shows that `kube-scheduler-simulator` (Apache-2.0, last activity 2025-09-21) and `cluster-capacity` (Apache-2.0, last activity 2021-02-03) simulate the scheduler over a cluster snapshot and show pods that cannot schedule on remaining nodes, but neither gives a drain list or an offline test seam and both need a running simulator and a cluster state import. The issue asks for an offline test inside `devops_cli`.
- **Check only `spec.nodeSelector`.** The issue names required node affinity and the RuntimeClass `scheduling.nodeSelector` as pinning mechanisms too. The Kubernetes RuntimeClass schema says `scheduling.nodeSelector` is merged with the pod node selector (`https://kubernetes.io/docs/reference/kubernetes-api/cluster-resources/runtime-class-v1/`).
- **Also exclude cordoned nodes, tainted nodes and nodes without free resources.** Those states change at run time and the issue and acceptance criteria name the label of one node only. Adding them would make the list depend on transient state and would require reading taints, allocatable resources and the existing pod set.
- **Reuse the private selector helpers of `src/devops_cli/k8s/volume_move.py`.** `_NODE_SELECTOR_OPERATORS`, `_expression_matches` and `_term_matches` (`src/devops_cli/k8s/volume_move.py:858-884`) are private to the `k8s` package, use `_Node` tuple labels (`:210-219`), and refuse `matchFields` and `Gt`/`Lt` (`:944-952`). The issue needs `matchFields` `metadata.name`; importing private helpers across packages or widening them for a different command would change the k8s volume move contract.
- **Add a separate `selector_pinned_workloads` function and union the results.** Two functions repeat the `is_evicted` filter and the `workload` call. One `pinned_workloads` keeps one call site in `Cluster.down_during_apply`.

## Risks / Trade-offs

- A failed node or RuntimeClass read now hides the whole list behind the existing `apply_pinned_unread` line, as a failed claims or volumes read already does. The line names the failed read, and the command still does not stop for it.
- A pod whose `runtimeClassName` names a class that the read does not return is not reported as selector-pinned. This avoids a false claim and matches the current conservative treatment of unread data.
- Node labels change at run time; the list reflects the labels in the `kubectl get nodes -o json` read at drain time, which is the same snapshot the drain check uses.
- The selector evaluator covers node labels and `metadata.name` only. A future Kubernetes selector operator or field makes a node not match instead of claiming a false pin; a new operator needs a table entry and a test.

## Open Questions

None.
