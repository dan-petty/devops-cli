# Spec Delta

## Purpose

Defines what the gRPC check of `devops sandbox probe` requests, how it carries a service name, and what it reports for each health status and failure.

## ADDED Requirements

### Requirement: gRPC service option

`devops sandbox probe` SHALL accept a `--service` option and pass its value in the `grpc.health.v1.Health/Check` request. Without the option, the request SHALL use an empty service name for the whole server.

#### Scenario: Named service reaches the health server

- **WHEN** a test runs `devops sandbox probe` with `--protocol grpc --service checkout` against a local gRPC health server
- **THEN** the server receives a `Health/Check` request for service `checkout`

#### Scenario: No service checks the whole server

- **WHEN** a test runs `devops sandbox probe` with `--protocol grpc` and no `--service` against a local gRPC health server
- **THEN** the server receives a `Health/Check` request with an empty service name

### Requirement: Serving health status passes

The gRPC check SHALL report `PASS` only when `Health/Check` returns `SERVING`. The result message SHALL name the returned status and the requested service when one is given.

#### Scenario: Health server returns SERVING

- **WHEN** a test runs the gRPC probe against a local health server that returns `SERVING` for the requested service
- **THEN** the result has status `PASS` and its message names `SERVING` and the service

### Requirement: Not serving health status fails

The gRPC check MUST report `FAIL` when `Health/Check` returns `NOT_SERVING`, and the message SHALL name the requested service when one is given.

#### Scenario: Health server returns NOT_SERVING for a named service

- **WHEN** a test runs the gRPC probe with service `checkout` against a local health server that returns `NOT_SERVING` for `checkout`
- **THEN** the result has status `FAIL` and its message contains `checkout` and `NOT_SERVING`

### Requirement: Non-gRPC TCP listener fails

The gRPC check MUST report `FAIL` when an open TCP port does not run a gRPC server.

#### Scenario: Open TCP port speaks HTTP

- **WHEN** a test starts an HTTP listener on a local TCP port and runs the gRPC probe against that port
- **THEN** the result has status `FAIL`

### Requirement: Missing health service fails

The gRPC check MUST report `FAIL` when the server does not implement `grpc.health.v1.Health`, and the message SHALL say that the health service is not available.

#### Scenario: Server has no health service

- **WHEN** a test runs the gRPC probe against a local gRPC server that implements no health service
- **THEN** the result has status `FAIL` and its message contains `health service is not available`

### Requirement: Unknown service name fails

The gRPC check MUST report `FAIL` when `Health/Check` returns `NOT_FOUND` for the requested service name, and the message SHALL name that service.

#### Scenario: Health server returns service unknown

- **WHEN** a test runs the gRPC probe with a service name that a local health server does not know
- **THEN** the result has status `FAIL` and its message contains the service name

### Requirement: Health check timeout is reported

The gRPC check SHALL stop the call at the probe timeout and report `TIMEOUT` when the server does not answer before the deadline.

#### Scenario: Health server answers after the timeout

- **WHEN** a test runs the gRPC probe with a short timeout against a local health server that delays its response beyond that timeout
- **THEN** the result has status `TIMEOUT`

### Requirement: gRPC target is vetted before dial

The gRPC check SHALL resolve the target once at the private egress level and dial only the admitted IP addresses. It MUST report `FAIL` when the target address is refused.

#### Scenario: Target resolves to a refused address

- **WHEN** the target host resolves to a cloud metadata address
- **THEN** the result has status `FAIL` and its message says the destination is a cloud metadata address

### Requirement: Probe help names the service option

The help of `devops sandbox probe` SHALL document the `--service` option and its purpose.

#### Scenario: Probe help names the service option

- **WHEN** a test reads the help of `devops sandbox probe`
- **THEN** the output contains `--service` and the help text of the option
