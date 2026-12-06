## MODIFIED Requirements

### Requirement: Example ConfigMap sets default implement effort
The example ConfigMap SHALL hold `roadmap.implement.effort` with its default value.

#### Scenario: Example ConfigMap validates default implement effort
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` renders `k8s/devops/configmap.yaml`
- **THEN** the validated `roadmap.implement.effort` setting is `low` and then `medium`
