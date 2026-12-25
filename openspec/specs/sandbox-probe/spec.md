# sandbox-probe Specification

## Purpose

Defines what the gRPC check of `devops sandbox probe` requests, how it carries a service name, and what it reports for each health status and failure.

## Requirements

### Requirement: gRPC service option

`devops sandbox probe` SHALL accept a `--service` option and pass its value in the `grpc.health.v1.Health/Check` request. Without the option, the request SHALL use an empty service name for the whole server.

#### Scenario: Named service reaches the health server

- **WHEN** a test runs `devops sandbox probe` with `--protocol grpc --service checkout` against a local gRPC health server
- **THEN** the server receives a `Health/Check` request for service `checkout`

#### Scenario: No service checks the whole server

- **WHEN** a test runs `devops sandbox probe` with `--protocol grpc` and no `--service` against a local gRPC health server
- **THEN** the server receives a `Health/Check` request with an empty service name

### Requirement: Only a serving health status passes

The gRPC check SHALL report `PASS` only when `Health/Check` returns `SERVING`, and `FAIL` for each other status that it returns. The result message SHALL name the returned status. Each result message SHALL name the requested service when one is given.

#### Scenario: Health server returns SERVING

- **WHEN** a test runs the gRPC probe against a local health server that returns `SERVING` for the requested service
- **THEN** the result has status `PASS` and its message names `SERVING` and the service

#### Scenario: Health server returns NOT_SERVING for a named service

- **WHEN** a test runs the gRPC probe with a service name for which a local health server returns `NOT_SERVING`
- **THEN** the result has status `FAIL` and its message contains the service name and `NOT_SERVING`

### Requirement: An open port with no gRPC server does not pass

The gRPC check MUST NOT report `PASS` for an open TCP port that runs no gRPC server. It SHALL report `FAIL` when the listener answers with something other than gRPC, and `TIMEOUT` when the listener does not answer before the timeout.

#### Scenario: Open TCP port speaks HTTP

- **WHEN** a test starts an HTTP listener on a local TCP port and runs the gRPC probe against that port
- **THEN** the result has status `FAIL`

#### Scenario: Open TCP port stays silent

- **WHEN** a test runs the gRPC probe with a timeout of 0.2 seconds against a local TCP listener that never answers
- **THEN** the result has status `TIMEOUT`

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

### Requirement: The gRPC check dials only vetted addresses

The gRPC check SHALL resolve the target one time at the private egress level and dial only the admitted IP addresses, in their order and each for at most the probe timeout. It SHALL dial the next address when an address does not answer or refuses the connection, and SHALL stop at the first answer. It SHALL take no proxy from the environment, and SHALL send the target as the authority of the request. It MUST report `FAIL` when an address of the target is refused.

#### Scenario: Target resolves to a refused address

- **WHEN** the target host resolves to a cloud metadata address
- **THEN** the result has status `FAIL` and its message says the destination is a cloud metadata address

#### Scenario: Two addresses fail and the environment names a proxy

- **WHEN** the target host resolves to an address that refuses the connection, an address that never answers and the address of a serving health server, and `http_proxy` and `GRPC_ADDRESS_HTTP_PROXY` name a port that refuses connections
- **THEN** the result has status `PASS` and the probe resolved the host one time

#### Scenario: The first address answers

- **WHEN** the target host resolves to the address of a health server that returns `NOT_SERVING` and to an address that refuses the connection
- **THEN** the result message names `NOT_SERVING`

#### Scenario: Server routes by host name

- **WHEN** a test runs the gRPC probe against `svc.example.com:<port>`
- **THEN** the authority of the request is `svc.example.com:<port>`

### Requirement: The result table prints a message as text

The result table of `devops sandbox probe` SHALL print each message and each target as text, and SHALL NOT read a part in brackets as markup.

#### Scenario: Server ends the call with an error text in brackets

- **WHEN** a health server ends the call with `INTERNAL` and the details `[/run/db] refused`, and a test runs `devops sandbox probe` with `--protocol grpc`
- **THEN** the output contains `INTERNAL: [/run/db] refused` and the command exits 1

#### Scenario: Target is an IPv6 address

- **WHEN** a test runs `devops sandbox probe` with `--protocol grpc` for the target `[fd00:ec2::254]:9`
- **THEN** the title and the target column contain `[fd00:ec2::254]:9`

### Requirement: Probe help names the service option

The help of `devops sandbox probe` SHALL document the `--service` option and its purpose.

#### Scenario: Probe help names the service option

- **WHEN** a test reads the help of `devops sandbox probe`
- **THEN** the output contains `--service` and the help text of the option
