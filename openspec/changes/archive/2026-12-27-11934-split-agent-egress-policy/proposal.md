# Proposal: Split the agent-egress policy by type

## Why

NetworkPolicy `agent-egress` of the proxy (#11328) has the types `Ingress` and `Egress` and holds rules of both. The environment refuses this form at admission, so Argo CD cannot sync `k8s/devops` at release 0.445.0 or at a later release (#11934). `k8s/README.md` has the rule of one type, but no check of the repository held it.

## What Changes

- `k8s/devops/agent-egress/networkpolicy.yaml` holds two policies in the place of `agent-egress`: `agent-egress-ingress` with the type `Ingress`, and `agent-egress-egress` with the type `Egress`. Both have the pod selector and the rules of the old policy, so no rule gets wider.
- The new kube-linter check `network-policy-one-type` finds a NetworkPolicy with both types.
- `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md` (SC3) and `k8s/README.md` name the policy and the check.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-network-policies`: each NetworkPolicy of the product base has one type.

## Impact

- `k8s/devops/agent-egress/networkpolicy.yaml`, `.kube-linter.yaml`, `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md` and `k8s/README.md`.
- No NetworkPolicy `agent-egress` is in the cluster, because no release that holds it was synced there. So the sync deletes nothing.

## Feasibility

**Premise verdict:** holds

- `kubectl apply --dry-run=server` of the render of `k8s/devops` on `main`, with the kustomize block of the homelab Application, refuses one object of 149: `networkpolicies.networking.k8s.io "agent-egress" is forbidden: ValidatingAdmissionPolicy 'networkpolicy-egress-alone'`. With this change, it admits all 150 objects.
- The render holds 40 NetworkPolicies: 34 with the type `Egress` and 6 with the type `Ingress`. The new check gives one finding on `main`, for `agent-egress`.

## Existing Tool Considered

kube-linter 0.8.3 covers the need with its template `cel-expression`. It has no default check for the types of a NetworkPolicy.
