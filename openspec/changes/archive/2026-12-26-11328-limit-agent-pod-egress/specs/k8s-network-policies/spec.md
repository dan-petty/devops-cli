## MODIFIED Requirements

### Requirement: Argo Workflow pods reach the API server on TCP 6443 only
The stack SHALL hold NetworkPolicy `argo-workflow-egress`. It SHALL select each pod with the label key `workflows.argoproj.io/workflow` (operator `Exists`) and set `policyTypes: [Egress]`. Its rule for the API server SHALL admit TCP 6443 to the private ranges `10.0.0.0/8`, `172.16.0.0/12` and `192.168.0.0/16` only. Its other rule SHALL admit TCP 8333 of namespace `object-store`.

#### Scenario: The rendered Workflow policy
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops`
- **THEN** the check passes only when `argo-workflow-egress` admits an agent pod to no public address
