# roadmap-service-deployment Delta Specification

## MODIFIED Requirements

### Requirement: The Service rolls with a surge release
`deployment/roadmap-service` SHALL set `replicas: 1` and `RollingUpdate` with `maxSurge: 1` and `maxUnavailable: 0`, so the old pod gets SIGTERM only after `/readyz` passes on the new pod. The new pod SHALL run on the home volume node beside the old pod, and readiness SHALL NOT wait for the Lease `roadmap-service-rows`.

#### Scenario: The manifest checks
- **WHEN** `uv run devops ci --check --only k8s,kube-linter` runs
- **THEN** both rows pass, and `kube-linter` checks `deployment/roadmap-service` with no exception annotation

#### Scenario: A release of the Service
- **WHEN** a release replaces the pod, and a person runs `kubectl -n devops rollout status deployment/roadmap-service` and `kubectl -n devops get pods -l app.kubernetes.io/name=roadmap-service -w`
- **THEN** the rollout completes, the new pod is `Ready` before the old pod stops, `kubectl -n devops get lease roadmap-service-rows -o jsonpath='{.spec.holderIdentity}'` names the new pod only after the old pod drains, and `uv run devops gh api 'app/hook/deliveries?per_page=100' --jq '[.[] | select(.delivered_at >= "<start of the release>" and .status_code >= 500)] | length'` prints `0`

## ADDED Requirements

### Requirement: Deployment injects the App webhook secret
`deployment/roadmap-service` SHALL read optional `DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET` from Secret `devops/devops-cli` and MUST NOT reference `DEVOPS_CLI_SERVICE_WEBHOOK_SECRETS`.

#### Scenario: Webhook secret environment key
- **WHEN** `uv run devops ci --check --only k8s` validates `deployment/roadmap-service` and `CLUSTER_SECRETS`
- **THEN** the deployment sets optional `DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET`, and `DEVOPS_CLI_SERVICE_WEBHOOK_SECRETS` is absent from both
