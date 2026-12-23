# Proposal: #11200

## Why
`Cluster.down_during_apply` in `src/devops_cli/infra/nodes.py` reads `runtimeclasses.node.k8s.io` before draining a node, but `ClusterRole/devops-cli-infra-apply` in `k8s/devops/infra-apply-rbac.yaml` grants no rule for API group `node.k8s.io`. Live check confirmed `kubectl auth can-i list runtimeclasses.node.k8s.io --as=system:serviceaccount:devops:devops-cli-infra-apply` returns `no`. Because `down_during_apply` returns only the `"not read"` line when any of its four reads fails, the apply report omits every workload that would be down during the apply.

## What Changes
- Grant `get` and `list` on `runtimeclasses` in API group `node.k8s.io` to `ClusterRole/devops-cli-infra-apply` in `k8s/devops/infra-apply-rbac.yaml`, and document the rule in the file header.
- Add `test_every_kubectl_get_in_cluster_is_allowed_by_infra_apply_rbac` in `tests/infra/test_nodes.py`, which parses every `("get", ...)` tuple in `src/devops_cli/infra/nodes.py` and checks that `ClusterRole/devops-cli-infra-apply` permits the required verb (`list` for collection reads, `get` for named reads).

## Capabilities
- Modified: `infra-apply` — add the `node.k8s.io/runtimeclasses` (`get`, `list`) RBAC rule for `devops-cli-infra-apply`.

## Impact
- `Cluster.down_during_apply` can read `RuntimeClass` resources in the cluster once Argo CD syncs the manifest.
- Any future `kubectl get` added to `src/devops_cli/infra/nodes.py` without a matching RBAC rule fails unit tests immediately.

## Feasibility
Confirmed live on 2026-12-23:
- `kubectl auth can-i list runtimeclasses.node.k8s.io --as=system:serviceaccount:devops:devops-cli-infra-apply` returned `no`.
- `ClusterRole/devops-cli-infra-apply` is tracked by Argo CD (`argocd.argoproj.io/tracking-id`).
- `test_every_kubectl_get_in_cluster_is_allowed_by_infra_apply_rbac` failed with `{'node.k8s.io/runtimeclasses': ['list']}` before the manifest edit.

## Existing Tool Considered
Not applicable; minimal RBAC manifest fix and unit test.
