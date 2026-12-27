## MODIFIED Requirements

### Requirement: The roadmap Service pod sends the user router
The container of Deployment `roadmap-service` SHALL read `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from key `router` of Secret `valkey-roadmap-auth` through an optional `secretKeyRef`, and `k8s/devops/configmap.yaml` SHALL name the user `router` in `roadmap.state.username`. No container `agent` of a Job SHALL get a key of the store. The aclfile SHALL give neither `router` nor `agent` a kind of the brain index (`roadmap-state/store`, #9700).

#### Scenario: The k8s check validates the Deployment
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- **THEN** the check builds `k8s/devops` with the variable of the Deployment, reports no finding for the aclfile of `valkey-roadmap`, and exits 0, and the Deployment and the ConfigMap name `router`
