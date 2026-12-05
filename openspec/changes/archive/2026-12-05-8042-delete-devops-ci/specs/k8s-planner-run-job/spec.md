## MODIFIED Requirements

### Requirement: The kustomization and deploy-stack hold the new files
The kustomization of the roadmap Service and `deploy-stack` SHALL list the CronJob and the NetworkPolicy.

#### Scenario: A read of the kustomization
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops`
- **THEN** the render holds CronJob `devops-cli-planner-run` and its NetworkPolicy, and the check passes only when `deploy-stack` or an owned exemption applies every NetworkPolicy under `k8s/`
