## MODIFIED Requirements

### Requirement: Kubernetes manifest checks pass
The updated `k8s/devops/roadmap-service/admissionpolicy.yaml` SHALL pass the hooks `kubeconform` and `kube-linter`.

#### Scenario: Kubernetes gate passes
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command exits 0 with no manifest or CEL admission failure
