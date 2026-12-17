# Proposal: #10456

## Why

`devops infra node reboot` and `devops infra apply` announce the workloads that stay down until the node is uncordoned in `down_during_drain` and `down_during_apply` (#10456). The list holds only pods that mount a volume that only the node can mount (`pinned_workloads` in `src/devops_cli/infra/nodes.py:227-255`). A pod can be pinned to one node with no such volume by `spec.nodeSelector`, by required node affinity, or by the `scheduling.nodeSelector` of its RuntimeClass when only one node has the label. Such a pod stays Pending until the uncordon and the list omits it, so the maintenance announcement is incomplete.

## What Changes

- Extend `pinned_workloads` in `src/devops_cli/infra/nodes.py` with the Nodes and RuntimeClasses, and add a pure `selector_pinned` helper. A pod is selector-pinned when its combined node constraints are non-empty and match the target node and no other node.
- Evaluate `spec.nodeSelector`, `spec.affinity.nodeAffinity.requiredDuringSchedulingIgnoredDuringExecution.nodeSelectorTerms` (`matchExpressions` and `matchFields` `metadata.name`), and the RuntimeClass `scheduling.nodeSelector` against node labels and names. Evaluate the Kubernetes node selector operators `In`, `NotIn`, `Exists`, `DoesNotExist`, `Gt` and `Lt`. Terms are ORed and expressions inside a term are ANDed.
- `Cluster.down_during_apply` SHALL read `kubectl get nodes -o json` and `kubectl get runtimeclasses.node.k8s.io -o json` with the existing `_kubectl` helper. A failed read of any of the four reads SHALL return one line with the `apply_pinned_unread` message.
- Keep the volume pinning (`is_pinned`) and the exclusion of DaemonSet, mirror and ended pods (`is_evicted`).
- Update the down lines `apply_down` and `node_down` in `src/devops_cli/lang/en/messages.py` and the descriptions of `down_during_apply` and `down_during_drain` in `src/devops_cli/models/infra.py` so they name a node constraint, not only a mounted volume.
- Add offline tests in `tests/infra/test_nodes.py`, `tests/commands/test_infra_apply.py` and `tests/commands/test_infra_node.py`, with fake cluster support in `tests/support/infra.py`.
- This changes observable output and the list in `devops infra apply` and `devops infra node reboot`, so it carries spec deltas for `infra-apply` and `infra-node`.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `infra-apply`: the requirement "The apply names the workloads that only the node can run" also covers node selector, required node affinity and RuntimeClass selector pinning, and a failed read of the nodes or RuntimeClasses.
- `infra-node`: a requirement for the `down_during_drain` list of the node commands with the same pinning rules and the failed read line.

## Impact

- Source: `src/devops_cli/infra/nodes.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/models/infra.py`, and the module docstrings of `src/devops_cli/infra/node_run.py` and `src/devops_cli/infra/apply.py`.
- Tests: `tests/infra/test_nodes.py`, `tests/commands/test_infra_apply.py`, `tests/commands/test_infra_node.py`, `tests/support/infra.py`.
- No new dependency, setting, manifest, network egress or command option. The new reads use the existing kube context and `kubectl` process seam.

## Feasibility

**Premise verdict:** holds

- This checkout is version 0.375.1 (`pyproject.toml:7`) at `3e2059e1d`. `pinned_workloads` iterates the volumes of a pod and adds a workload only when `is_pinned` matches the node (`src/devops_cli/infra/nodes.py:227-255`). `Cluster.down_during_apply` reads only `CLAIMS_ARGS` and `VOLUMES_ARGS` (`src/devops_cli/infra/nodes.py:471-485`). `node_run._drain` sets `work.down = cluster.down_during_apply(work.node, pods)` (`src/devops_cli/infra/node_run.py:330`), and the node report copies it to `down_during_drain` (`src/devops_cli/infra/node_run.py:294`).
- The dry-run form of the reproduction starts no process and reads no pod (`src/devops_cli/commands/infra.py:523-525`), so the list appears in a real run or its JSON report. The missing selector-pinned workload is present in both callers.
- Ran `uv run pytest -n 4 tests/infra/test_nodes.py -q` at this commit: `34 passed in 26.90s`.
- Kubernetes documents that `nodeSelector` requires each label, node affinity terms are ORed and expressions are ANDed, and `RuntimeClass.scheduling.nodeSelector` is merged with the pod node selector (`https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/`, `https://kubernetes.io/docs/reference/kubernetes-api/cluster-resources/runtime-class-v1/`).

## Existing Tool Considered

The alternatives check in #10456 records `kube-scheduler-simulator` (Apache-2.0, last activity 2025-09-21) as in-use, and searched `cluster-capacity` (Apache-2.0, last activity 2021-02-03). Both simulate the Kubernetes scheduler over a cluster snapshot and show pods that cannot schedule on remaining nodes, but neither gives a drain list or an offline test seam, and both need a running simulator and a cluster state import. The issue acceptance criteria need an offline test inside `devops_cli`. This change adds a small pure evaluator in `src/devops_cli/infra/nodes.py` that evaluates the same node constraints over the nodes that `kubectl get nodes -o json` returns. Cost to build instead: about 3,000 tokens across source and tests, about 1 hour elapsed, and about 300 tokens to keep and fix per year as the stable Kubernetes selector operators evolve. Internal code deleted: none; the change extends `pinned_workloads` and `Cluster.down_during_apply` and keeps `is_pinned` and `is_evicted`.
