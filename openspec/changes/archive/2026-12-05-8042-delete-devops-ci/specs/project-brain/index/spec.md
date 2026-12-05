## MODIFIED Requirements

### Requirement: The roadmap Service pod reaches valkey-roadmap
The pod template of Deployment `roadmap-service` SHALL have the label `valkey-client: "true"`. The policy `roadmap-service-egress` SHALL hold one rule to the pods with the label `app.kubernetes.io/name: valkey` of namespace `devops` on TCP 6379, and no wider rule to the store.

#### Scenario: The k8s check validates the policy
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- **THEN** both rows pass, and the egress list of `roadmap-service-egress` is the rule of the API server and the rule of the store

### Requirement: The roadmap Service pod sends the user brain
The container of Deployment `roadmap-service` SHALL read `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from key `brain` of Secret `valkey-roadmap-auth` through an optional `secretKeyRef`, and `k8s/devops/configmap.example.yaml` SHALL name the user `brain` in `roadmap.state.username`. No Job template and no container `agent` SHALL get a key of the store. The aclfile of `valkey-roadmap` gives `brain` read and write on `~roadmap:v1:brain-*` and `agent` read only (`roadmap-state/store`).

#### Scenario: The k8s check validates the Deployment
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- **THEN** the check builds `k8s/devops` with the variable of the Deployment, reports no finding for the aclfile of `valkey-roadmap`, and exits 0
