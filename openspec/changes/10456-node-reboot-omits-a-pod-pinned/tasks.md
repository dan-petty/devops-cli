# Tasks

## 1. Evaluate selector pinning in the drain list

Kind: behavior. Reads: `src/devops_cli/infra/nodes.py`, `tests/infra/test_nodes.py`, `tests/support/infra.py`. Changes: `src/devops_cli/infra/nodes.py`, `tests/infra/test_nodes.py`.

- [ ] 1.1 Write the failing tests first in `tests/infra/test_nodes.py`. Use the Node and RuntimeClass JSON shapes from the sample source in `design.md`: a node with `metadata.name` and `metadata.labels`, and a RuntimeClass with `metadata.name` and `scheduling.nodeSelector`. Cover the acceptance criteria: a pod whose `spec.nodeSelector` matches the label of one node only is named; a pod whose selector matches two nodes is not named; a pod with required node affinity `matchExpressions` matching one node is named; a pod with required node affinity `matchFields` `metadata.name In [node-3]` is named; a pod whose RuntimeClass `scheduling.nodeSelector` matches one node only is named; a pod with a node-only volume is still named; a DaemonSet pod whose node selector matches one node is not named; a pod with no constraint is not named. Add tests for the operators `In`, `NotIn`, `Exists`, `DoesNotExist`, `Gt` and `Lt`, an empty term matching no node, and an unknown operator matching no node. On the base these tests fail because `pinned_workloads` and `selector_pinned` do not evaluate node constraints.
  - Verification: `$ uv run pytest -n 4 tests/infra/test_nodes.py` (fails before 1.2, passes after)
- [ ] 1.2 In `src/devops_cli/infra/nodes.py`, add the node selector operator table and pure helpers for one expression, one term (with `matchExpressions` and `matchFields` `metadata.name`), the pod's combined constraints and the RuntimeClass `scheduling.nodeSelector`. Add `selector_pinned(pod, nodes, runtimeclasses, node) -> bool` that returns true only when the pod has at least one constraint and the matching node set is exactly `{node}`. Extend `pinned_workloads` to take `nodes`, `runtimeclasses` and `node` and add a workload when the pod is volume-pinned or selector-pinned. Keep `is_pinned` and `is_evicted` unchanged. Export `selector_pinned` in `__all__` and keep each function under the complexity and nesting caps of `CONTRIBUTING.md` Quality limits.
  - Verification: `$ uv run pytest -n 4 tests/infra/test_nodes.py`

## 2. Read nodes and RuntimeClasses for down_during_apply

Kind: behavior. Reads: `src/devops_cli/infra/nodes.py`, `tests/support/infra.py`, `tests/infra/test_nodes.py`. Changes: `src/devops_cli/infra/nodes.py`, `tests/support/infra.py`, `tests/infra/test_nodes.py`.

- [ ] 2.1 Extend `FakeCluster` in `tests/support/infra.py` with a `runtimeclasses` mapping, an `extra_pods` mapping from node name to pod objects, and a set of resource kinds whose reads fail. Add failing tests in `tests/infra/test_nodes.py` for `Cluster.down_during_apply`: a node with a label and a pod whose `spec.nodeSelector` matches that label only names its workload; a second node with the same label does not name it; a failed `kubectl get nodes -o json` read returns one line with the `apply_pinned_unread` message; a failed `kubectl get runtimeclasses.node.k8s.io -o json` read returns one line with the `apply_pinned_unread` message. On the base the selector case fails and the new reads are not made.
  - Verification: `$ uv run pytest -n 4 tests/infra/test_nodes.py` (fails before 2.2, passes after)
- [ ] 2.2 In `src/devops_cli/infra/nodes.py`, add `RUNTIMECLASSES_ARGS = ("get", "runtimeclasses.node.k8s.io", "-o", "json")` beside `CLAIMS_ARGS` and `VOLUMES_ARGS`, export it in `__all__`, and make `Cluster.down_during_apply` read `CLAIMS_ARGS`, `VOLUMES_ARGS`, `GET_NODES_ARGS` and `RUNTIMECLASSES_ARGS` with `_kubectl`. Return the existing one-line `apply_pinned_unread` result when any read has a problem, and pass the four item lists to `pinned_workloads`. Update the module docstring bullet "Down during the apply" to name the node constraint and the two new reads.
  - Verification: `$ uv run pytest -n 4 tests/infra/test_nodes.py`

## 3. Show selector-pinned workloads in both commands and the messages

Kind: behavior. Reads: `src/devops_cli/infra/apply.py`, `src/devops_cli/infra/node_run.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/models/infra.py`, `tests/commands/test_infra_apply.py`, `tests/commands/test_infra_node.py`. Changes: `src/devops_cli/lang/en/messages.py`, `src/devops_cli/models/infra.py`, `src/devops_cli/infra/node_run.py`, `src/devops_cli/infra/apply.py`, `tests/commands/test_infra_apply.py`, `tests/commands/test_infra_node.py`.

- [ ] 3.1 Write the failing command tests first. In `tests/commands/test_infra_apply.py`, add a case with a node label and a Deployment pod whose `spec.nodeSelector` matches only that node, assert `down_during_apply` holds the workload, and update the existing `apply_down` message assertion to the new wording. In `tests/commands/test_infra_node.py`, add a reboot case with a node label and a pod whose node selector matches only that node, assert `down_during_drain` holds the workload and the printed `node_down` line names it, and add a case with two nodes that have the label that does not name it.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_infra_apply.py tests/commands/test_infra_node.py` (fails before 3.2, passes after)
- [ ] 3.2 Change `apply_down` and `node_down` in `src/devops_cli/lang/en/messages.py` from "because only its node can mount their volumes" to "because only its node can run them". Update the `down_during_apply` and `down_during_drain` descriptions in `src/devops_cli/models/infra.py`, the module docstring of `src/devops_cli/infra/nodes.py`, and the node description in `src/devops_cli/infra/node_run.py` to name a node constraint instead of only a mounted volume.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_infra_apply.py tests/commands/test_infra_node.py`

## 4. Integration checks

Kind: other. Reads: `openspec/changes/10456-node-reboot-omits-a-pod-pinned/tasks.md`. Changes: none.

- [ ] 4.1 Run the targeted tests together.
  - Verification: `$ uv run pytest -n 4 tests/infra/test_nodes.py tests/commands/test_infra_apply.py tests/commands/test_infra_node.py`
- [ ] 4.2 Run the static checks on the changed files.
  - Verification: `$ uv run ruff check src/devops_cli/infra/nodes.py src/devops_cli/lang/en/messages.py src/devops_cli/models/infra.py src/devops_cli/infra/node_run.py src/devops_cli/infra/apply.py tests/infra/test_nodes.py tests/support/infra.py tests/commands/test_infra_apply.py tests/commands/test_infra_node.py`
  - Verification: `$ uv run mypy src/devops_cli/infra/nodes.py`
- [ ] 4.3 Prove that the change folder is valid.
  - Verification: `$ uv run devops openspec validate 10456-node-reboot-omits-a-pod-pinned --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10456-node-reboot-omits-a-pod-pinned` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/infra/test_nodes.py tests/commands/test_infra_apply.py tests/commands/test_infra_node.py -q` on `main` and post one comment on #10456 with the result summary and the names of the selector-pinned tests that passed.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
