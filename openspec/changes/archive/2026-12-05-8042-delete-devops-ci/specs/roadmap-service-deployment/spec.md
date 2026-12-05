## MODIFIED Requirements

### Requirement: The devops stack includes the role-scoped MCP server and disables workload telemetry banners
`k8s/devops/kustomization.yaml` and `MANIFESTS_BY_STACK["devops"]` SHALL include `k8s/devops/mcp-server/` (`deployment.yaml`, `service.yaml`, `networkpolicy.yaml`, `networkpolicy-client.yaml`), and `mcp-server`, `cronjob-runner`, and `roadmap-service` SHALL set `DO_NOT_TRACK=1`, `OPENSPEC_TELEMETRY=0`, `OPENSPEC_NO_UPDATE_CHECK=1`, and `PYDANTIC_AI_NO_BANNER=1`.

#### Scenario: The devops kustomization and workload manifests are read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders Application `devops`, and a person reads the render
- **THEN** `mcp-server` is listed in `k8s/devops/kustomization.yaml` and `MANIFESTS_BY_STACK["devops"]`
- **AND** `mcp-server`, `cronjob-runner`, and `roadmap-service` set the four telemetry and banner opt-out variables

### Requirement: The Service rolls with a surge release
`deployment/roadmap-service` SHALL set `replicas: 1` and `RollingUpdate` with `maxSurge: 1` and `maxUnavailable: 0`, so the old pod gets SIGTERM only after `/readyz` passes on the new pod. The new pod SHALL run on the home volume node beside the old pod, and readiness SHALL NOT wait for the Lease `roadmap-service-rows`.

#### Scenario: The manifest checks
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** both rows pass, and `kube-linter` checks `deployment/roadmap-service` with no exception annotation

#### Scenario: A release of the Service
- **WHEN** a release replaces the pod, and a person runs `kubectl -n devops rollout status deployment/roadmap-service` and `kubectl -n devops get pods -l app.kubernetes.io/name=roadmap-service -w`
- **THEN** the rollout completes, the new pod is `Ready` before the old pod stops, `kubectl -n devops get lease roadmap-service-rows -o jsonpath='{.spec.holderIdentity}'` names the new pod only after the old pod drains, and `uv run devops gh api 'app/hook/deliveries?per_page=100' --jq '[.[] | select(.delivered_at >= "<start of the release>" and .status_code >= 500)] | length'` prints `0`

### Requirement: Deployment injects the App webhook secret
`deployment/roadmap-service` SHALL read optional `DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET` from Secret `devops/devops-cli` and MUST NOT reference `DEVOPS_CLI_SERVICE_WEBHOOK_SECRETS`.

#### Scenario: Webhook secret environment key
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `deployment/roadmap-service` and `CLUSTER_SECRETS`
- **THEN** the deployment sets optional `DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET`, and `DEVOPS_CLI_SERVICE_WEBHOOK_SECRETS` is absent from both

### Requirement: The implement task runs on a hosted gateway group
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set the model of `ai.tasks.implement` to a hosted gateway group.

#### Scenario: The template is read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the template
- **THEN** the model of the task `implement` is a group of the gateway
