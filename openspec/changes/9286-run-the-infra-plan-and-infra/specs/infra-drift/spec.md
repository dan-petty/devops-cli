# Spec Delta

## MODIFIED Requirements

### Requirement: Drift egress is SSH to node CIDRs only
The `infra-ssh-egress` NetworkPolicy SHALL admit TCP 22 egress from the drift pods (component `infra`) only to the configured node CIDRs. The `runner-infra-ssh-egress` NetworkPolicy SHALL admit TCP 22 egress from the runner pods of the rows `infra-plan` and `infra-apply` (label `roadmap.devops-cli/egress: infra-ssh`) only to the same node CIDRs.

#### Scenario: Rendered policy passes the Kubernetes check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command prints `k8s: <N> cases, 0 failed`
