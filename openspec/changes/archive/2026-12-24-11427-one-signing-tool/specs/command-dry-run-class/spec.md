# command-dry-run-class Specification

## REMOVED Requirements

### Requirement: docker-request-plans
**Reason**: The commands `docker sign` and `docker verify` are removed (#11427).
**Migration**: Replaced by `docker-engine-request-plans`.

## ADDED Requirements

### Requirement: docker-engine-request-plans
Seven commands in `docker` SHALL carry the `request-plan` dry-run class: `docker build`, `docker cache`, `docker images`, `docker prune`, `docker push`, `docker sandbox`, and `docker stats`.
Under dry run, each command SHALL make zero external requests, execute zero daemon socket calls, invoke zero subprocesses, and output its planned requests.

#### Scenario: Dry run on docker images
- **WHEN** user executes `devops docker images --dry-run`
- **THEN** the command prints planned Docker engine image listing requests and makes zero daemon calls

#### Scenario: Dry run on docker build
- **WHEN** user executes `devops docker build . -t test:latest --dry-run`
- **THEN** the command prints planned Docker engine build requests and makes zero daemon calls
