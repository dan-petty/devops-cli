# Spec Delta

## Purpose

Reports container removal outcomes accurately so `devops sandbox stop` and cleanup paths do not report or record a removal that did not occur.

## ADDED Requirements

### Requirement: remove_container raises unexpected removal errors

`DockerEngineService.remove_container` SHALL treat only a not-found container and a removal that is already in progress as a completed removal. It SHALL raise `DockerEngineError` with the text `Container removal failed` and the container ID for every other error.

#### Scenario: Container removal fails with a server error

- **WHEN** A Docker fake refuses `api.remove_container` with an HTTP 500 `APIError`
- **THEN** `remove_container` raises `DockerEngineError` with `Container removal failed` and the container ID in its details, and the container stays in the fake

### Requirement: remove_container accepts absent or removing container

`DockerEngineService.remove_container` SHALL return without error when the container is not found or when the daemon refuses the removal because a removal of that container is already in progress.

#### Scenario: Container is already absent

- **WHEN** `remove_container` is called for a container ID the Docker fake does not hold
- **THEN** the fake answers with `docker.errors.NotFound` and `remove_container` returns without an exception

#### Scenario: Container removal is already in progress

- **WHEN** A Docker fake refuses `api.remove_container` with an HTTP 409 `APIError` whose explanation is `removal of container busy is already in progress`
- **THEN** `remove_container` returns without an exception

### Requirement: sandbox stop keeps status on removal failure

`devops sandbox stop` SHALL keep the previous sandbox status and SHALL exit 1 when the container is not removed. The command SHALL report the removal error.

#### Scenario: Normal stop and removal both fail

- **WHEN** A Docker fake refuses both `api.stop` and `api.remove_container` with server errors and `devops sandbox stop` stops a registered instance
- **THEN** the command exits 1, its output holds `Container removal failed`, the registry keeps the previous `RUNNING` status, and the container stays in the fake

### Requirement: cleanup callers warn and keep the original failure

Each best-effort cleanup caller of `remove_container` SHALL catch a removal error, log a warning with the cause, and continue without replacing the original failure. The reporting path of `devops sandbox stop` SHALL propagate the removal error.

#### Scenario: Workload runner cleanup fails after a timeout

- **WHEN** A workload sandbox run times out and the Docker fake refuses the container removal with a server error
- **THEN** the runner logs a warning that names the removal failure, returns the timeout exit code 124, and does not replace the timeout error

#### Scenario: Failed container start cleanup fails

- **WHEN** A container start fails and the Docker fake also refuses removal of the created container
- **THEN** the deploy logs a warning that names the removal failure and raises `SandboxError` for the failed start

#### Scenario: Deploy rollback cleanup fails

- **WHEN** A deploy fails after the container starts and the Docker fake refuses the rollback removal
- **THEN** the deploy logs a warning that names the removal failure, keeps the original deploy error, and removes the pending instance from the registry
