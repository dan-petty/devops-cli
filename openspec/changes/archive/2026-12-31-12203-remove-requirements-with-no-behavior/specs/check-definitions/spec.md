# Spec Delta

## ADDED Requirements

### Requirement: A push, a pull request or a person starts the CI workflow
The workflow `.github/workflows/ci.yml` SHALL run on a push to `main`, on a pull request into `main` and on a manual run. No other event SHALL start it.

#### Scenario: The events of the last runs
- **WHEN** a person runs `devops gh run list -w ci.yml -L 200 --json event`
- **THEN** each event is `push`, `pull_request` or `workflow_dispatch`

## REMOVED Requirements

### Requirement: `tests/gate/` is deleted
**Reason**: The removal is complete. The requirement states only that a folder is absent.
**Migration**: The requirement "pre-commit holds each static check" states where the static checks are, and `make lint` runs them.
