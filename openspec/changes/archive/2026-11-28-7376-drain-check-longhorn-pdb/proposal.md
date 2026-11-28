# Proposal: #7376

## Why
Longhorn keeps a 0-allowed-disruption PodDisruptionBudget `instance-manager-<id>` in namespace `longhorn-system` on every schedulable storage node until the node is cordoned. Because `Cluster.drain_check` (`src/devops_cli/infra/nodes.py:421`) runs `kubectl drain --dry-run=server` before cordoning and stops on any non-zero exit (reading only the last line via `_kubectl`), every `devops infra node` drain/restart/reboot and `devops infra apply` fails on Longhorn storage nodes.

## What Changes
- Inspect every `error when evicting pods/"<pod>" -n "<namespace>"` line of `kubectl drain --dry-run=server` stderr/stdout in `Cluster.drain_check` (`src/devops_cli/infra/nodes.py`).
- Ignore a non-zero dry-run exit only when at least one eviction error is reported and every reported eviction pod is an `instance-manager-*` pod in namespace `longhorn-system`.
- Continue stopping and returning `apply_kubectl_failed` when any other pod (e.g., single-instance CloudNativePG or mixed output where `instance-manager-*` appears alongside another pod) or any non-eviction error occurs.
- Extend `FakeCluster` (`tests/support/infra.py`) with `drain_check_stderr` and add unit and command tests in `tests/infra/test_nodes.py`, `tests/commands/test_infra_node.py`, and `tests/commands/test_infra_apply.py`.

## Capabilities

### Modified Capabilities
- `infra-node`: Allow `Cluster.drain_check` to proceed when server dry-run fails solely on `longhorn-system` `instance-manager-*` PodDisruptionBudgets.

## Impact
- `src/devops_cli/infra/nodes.py`
- `tests/support/infra.py`, `tests/infra/test_nodes.py`, `tests/commands/test_infra_node.py`, `tests/commands/test_infra_apply.py`

## Feasibility
Verified against `src/devops_cli/infra/nodes.py` (`Cluster._kubectl`, `Cluster.drain_check`), `src/devops_cli/infra/apply.py`, `src/devops_cli/infra/node_run.py`, and `tests/support/infra.py`.

## Existing Tool Considered
The alternatives check on `#7376` recorded verdict `none` with no reusable preflight tool; parsing every eviction line inside `drain_check` takes ~25 lines of Python in `nodes.py`.
