## MODIFIED Requirements

### Requirement: The Service rolls with a surge release
`deployment/roadmap-service` SHALL set `replicas: 1` and `RollingUpdate` with `maxSurge: 1` and `maxUnavailable: 0`, so the old pod gets SIGTERM only after `/readyz` passes on the new pod. The new pod SHALL run on the home volume node beside the old pod, and readiness SHALL NOT wait for the Lease `roadmap-service-rows`.

#### Scenario: The manifest checks
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** both rows pass, and `kube-linter` checks `deployment/roadmap-service` with no exception annotation

#### Scenario: A release of the Service
- **WHEN** a release replaces the pod, and a person runs `kubectl -n devops rollout status deployment/roadmap-service` and `kubectl -n devops get pods -l app.kubernetes.io/name=roadmap-service -w`
- **THEN** the rollout completes, the new pod is `Ready` before the old pod stops, `kubectl -n devops get lease roadmap-service-rows -o jsonpath='{.spec.holderIdentity}'` names the new pod only after the old pod drains, and `uv run devops prometheus query 'max_over_time(devops_cli_service_webhook_delivery_failures{code=~"5.."}[2h])'` returns no sample above 0 (an empty result passes because a series starts only after a delivery receives that code)
