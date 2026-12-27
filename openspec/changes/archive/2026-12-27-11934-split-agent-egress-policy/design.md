# Design

## Context

See `proposal.md` - Why. `k8s/README.md` (NetworkPolicy) tells why a policy has one type: kube-router does not apply the ingress rules of a policy with both types to each connection (#6707, #6708).

## Goals / Non-Goals

**Goals:**

- Argo CD can sync `k8s/devops`.
- A policy with both types fails a check before the merge.

**Non-Goals:**

- Change a rule of the proxy or of its clients.
- Run the admission policies of an environment in the checks of this repository.

## Decisions

### D1: Two policies with the names of the rule

`k8s/README.md` gives the names `<name>-ingress` and `<name>-egress`, so the policies are `agent-egress-ingress` and `agent-egress-egress`. NetworkPolicies add up, so the two together admit what the one admitted.

### D2: The check reads the types as the API server sets them

A policy with no `policyTypes` gets `Ingress`, and `Egress` too when it has an egress rule. The check finds a policy that holds both after this default. It also finds both types with no egress rule, which the admission policy admits, because `k8s/README.md` refuses that form too. On seven test policies, it finds the three with both types and none of the other four.

## Rejected alternatives

- **An exception for `networkpolicy-egress-alone` in the environment**: rejected, because kube-router then skips the ingress rules of the policy (#6707).
- **A Rego check of Trivy in `.trivy/checks/`**: rejected, because `.kube-linter.yaml` holds the other NetworkPolicy checks (`non-isolated-pod`, `agent-pod-public-egress`), and one CEL expression says the rule.
- **A pytest test**: rejected, because `docs/TESTING.md` says that no test asserts a value of a manifest.

## Risks / Trade-offs

- [Another admission policy of the environment can refuse an object of a later change] → No check of this repository reads those policies. A server dry run of the render finds it before the merge.

## Migration Plan

The next release holds both policies. Argo CD makes them in the sync that adds the proxy.
