# Spec Delta

## REMOVED Requirements

### Requirement: CI freshness job removed
**Reason**: The removal is complete. The requirement states only that a job is absent.
**Migration**: The requirement "Outdated and tracked gauges" states how `devops telemetry freshness` counts the outdated dependencies.

### Requirement: Schedule comment removed
**Reason**: The removal is complete. One part states only that a comment is absent. The other part, that no schedule starts the CI workflow, is a behavior.
**Migration**: The requirement "A push, a pull request or a person starts the CI workflow" of `check-definitions` holds the behavior.
