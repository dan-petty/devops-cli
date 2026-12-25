# sandbox-removal Specification

## Purpose

Reports container removal outcomes accurately so `devops sandbox stop` and cleanup paths do not report or record a removal that did not occur.

## Requirements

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

`devops sandbox stop` SHALL keep the previous sandbox status and SHALL exit 1 when the container is not removed. The command SHALL report the removal error with the instance ID or the name that the user gave, and with the instance ID when `--all` is set. With `--all`, the command SHALL go on with the next sandbox after a failed removal. At the end, it SHALL report each failed removal and SHALL exit 1.

#### Scenario: Normal stop and removal both fail

- **WHEN** A Docker fake refuses both `api.stop` and `api.remove_container` with server errors and `devops sandbox stop` stops a registered instance
- **THEN** the command exits 1, its output holds `Container removal failed`, the registry keeps the previous `RUNNING` status, and the container stays in the fake

#### Scenario: One of two removals fails with --all

- **WHEN** The registry holds two `RUNNING` sandboxes, the Docker fake refuses the stop and the removal of the first one only, and the CLI runs `devops sandbox stop --all`
- **THEN** the command exits 1, its output holds the instance ID of the first sandbox and `Container removal failed`, the first status stays `RUNNING`, the second status is `STOPPED`, and the second container is not in the fake

### Requirement: sandbox stop accepts an entry without a container

`devops sandbox stop` SHALL request no container stop and no container removal for a registry entry with an empty container ID. It SHALL set the status `STOPPED`, SHALL free the reserved host ports of the entry and SHALL exit 0.

#### Scenario: A killed deploy left a pending entry

- **WHEN** The registry holds a `PENDING` entry with an empty container ID and one reserved host port, the Docker fake raises `docker.errors.NullResource` for `api.stop` and `api.remove_container`, and the CLI runs `devops sandbox stop` for that entry
- **THEN** the command exits 0, the status is `STOPPED`, the registry reports no allocated host port, and the fake receives no `api.stop` call and no `api.remove_container` call

### Requirement: cleanup callers warn and keep the original failure

Each best-effort cleanup caller of `remove_container` SHALL catch a removal error, log a warning with the cause, and continue without replacing the original failure. `WorkloadSandboxEngine.stop` is not a cleanup caller and SHALL raise the removal error.

#### Scenario: Workload runner cleanup fails after a timeout

- **WHEN** A workload sandbox run times out and the Docker fake refuses the container removal with a server error
- **THEN** the runner logs a warning that names the removal failure, returns the timeout exit code 124, and does not replace the timeout error

#### Scenario: Failed container start cleanup fails

- **WHEN** A container start fails and the Docker fake also refuses removal of the created container
- **THEN** the deploy logs a warning that names the removal failure and raises `SandboxError` for the failed start

#### Scenario: Deploy rollback cleanup fails

- **WHEN** A deploy fails after the container starts and the Docker fake refuses the rollback removal
- **THEN** the deploy logs a warning that names the removal failure, keeps the original deploy error, and removes the pending instance from the registry
