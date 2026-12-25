## REMOVED Requirements

### Requirement: Rollout mutation failure handling
**Reason**: Its scenario describes the action `abort_failed` of the rollout analysis, and the AnalysisTemplate of Argo Rollouts does that analysis in the cluster.
**Migration**: Write an AnalysisTemplate. The requirement "A refused Rollout mutation ends the command with status 1" holds the refused mutation.

## ADDED Requirements

### Requirement: A refused Rollout mutation ends the command with status 1
When the Kubernetes API server refuses the mutation of `devops argo rollouts promote`, `devops argo rollouts abort` or `devops argo rollouts restart`, the command SHALL print one error line that names the Rollout and its namespace, and exit with status 1.

#### Scenario: A refused status patch
- **WHEN** `devops argo rollouts promote frontend` or `devops argo rollouts abort frontend` runs and the API server answers the status patch with HTTP 503
- **THEN** the command exits with status 1 and prints an error that names `frontend`
