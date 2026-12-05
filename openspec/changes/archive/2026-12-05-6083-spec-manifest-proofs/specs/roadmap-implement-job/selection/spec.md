## REMOVED Requirements

### Requirement: The example ConfigMap holds the effort setting
**Reason**: Rename scenario heading from static file-read test title to settings validation (#6083).
**Migration**: Replaced below by `Example ConfigMap sets default implement effort`.

## ADDED Requirements

### Requirement: Example ConfigMap sets default implement effort
The example ConfigMap SHALL hold `roadmap.implement.effort` with its default value.

#### Scenario: Example ConfigMap validates default implement effort
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` renders `k8s/devops/configmap.example.yaml`
- **THEN** the validated `roadmap.implement.effort` setting is `low` and then `medium`
