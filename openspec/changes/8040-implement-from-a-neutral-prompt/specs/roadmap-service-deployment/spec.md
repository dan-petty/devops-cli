## ADDED Requirements

### Requirement: The implement task runs on a hosted gateway group
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set the model of `ai.tasks.implement` to a hosted gateway group.

#### Scenario: The template is read
- **WHEN** `uv run devops ci --check --only k8s` runs on the template
- **THEN** the model of the task `implement` is a group of the gateway

## REMOVED Requirements

### Requirement: The ConfigMap template holds the doubled implement limits
**Reason**: The two ladder settings and the token budgets are gone (#8040).
**Migration**: None.

### Requirement: The implement job runs on a hosted gateway group
**Reason**: The requirement `The implement task runs on a hosted gateway group` replaces it (#8040).
**Migration**: None.
