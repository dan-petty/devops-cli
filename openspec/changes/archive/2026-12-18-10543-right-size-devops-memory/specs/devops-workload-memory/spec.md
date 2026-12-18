## ADDED Requirements

### Requirement: Roadmap service keeps its memory
The container `service` of `roadmap-service` SHALL keep its memory request and limit while an OOM kill of the last 30 days shows that its 7-day maximum is too low.

#### Scenario: The rendered Deployment
- **WHEN** `kubectl kustomize k8s/devops/roadmap-service` renders the Deployment
- **THEN** the `service` container requests `1536Mi` and is limited to `6Gi`.
