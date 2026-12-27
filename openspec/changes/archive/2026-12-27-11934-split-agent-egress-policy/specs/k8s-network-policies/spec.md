# k8s-network-policies Specification Delta

## ADDED Requirements

### Requirement: Each NetworkPolicy has one type
Each NetworkPolicy of `k8s/devops` SHALL have the type `Ingress` or the type `Egress`, and SHALL NOT have both. A policy with no `policyTypes` counts with the types that the API server gives it: `Ingress`, and also `Egress` when it has an egress rule.

#### Scenario: A policy with both types
- **WHEN** `uv run devops k8s lint k8s/devops` runs on a tree where a NetworkPolicy has `policyTypes: [Ingress, Egress]`, or has an egress rule and no `policyTypes`
- **THEN** it exits non-zero and names the check `network-policy-one-type` and the policy

#### Scenario: The policies of the proxy
- **WHEN** `uv run devops k8s lint k8s/devops` runs on the committed tree
- **THEN** it exits 0, and the policies `agent-egress-ingress` and `agent-egress-egress` select the pods of the proxy with one type each
