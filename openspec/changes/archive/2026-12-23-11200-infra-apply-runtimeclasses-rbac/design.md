# Design

## Decisions
1. **Grant `get` and `list` on `node.k8s.io/runtimeclasses`.** Matches the existing read-only convention for `pods`, `persistentvolumeclaims`, `persistentvolumes`, and `nodes`, and satisfies the issue acceptance criteria.
2. **Parse `src/devops_cli/infra/nodes.py` with `ast` in the RBAC test.** Checking every `("get", ...)` tuple catches conditional branches (such as `current_pod_node` and `check_cnpg_guards`) that a single fake cluster run might miss, and fails if a new unknown resource token is added.

## Rejected alternatives
- **Suppress the missing `runtimeclasses` error in `down_during_apply`.** Rejected because `RuntimeClass` node selectors are part of the pinned-workload calculation, and the ClusterRole should match the code's real reads.
