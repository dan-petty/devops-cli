# Spec Delta

## ADDED Requirements

### Requirement: The cache tier warns once for each refused command

The Valkey cache tier SHALL log the first failed command of each op and error label in a process at WARNING, and the message SHALL name the op, the error label and the reply text.

#### Scenario: The first reply error of an op warns

- **WHEN** a tier whose breaker is closed sends a command on op `get` and Valkey answers with a reply error whose label is `reply` and whose text is NOPERM
- **THEN** the tier logs one WARNING record, and its message names `get`, `reply` and NOPERM

### Requirement: Later refusals of one op stay at debug

The Valkey cache tier MUST log each later failed command of the same op and error label at debug level only.

#### Scenario: The second reply error of an op is quiet

- **WHEN** the tier sends a second command on the same op that gets a reply error with the same error label
- **THEN** the tier logs no new WARNING record, and it logs one debug record for that failure

### Requirement: A refused command leaves the breaker and the counter as they are

A reply error MUST NOT open the circuit breaker of the tier, and each refused command SHALL add one to `devops_cli_valkey_cache_errors_total` with its op and error label.

#### Scenario: A reply error leaves the breaker closed

- **WHEN** a reply error goes through a tier whose breaker is closed
- **THEN** the breaker stays closed, and `devops_cli_valkey_cache_errors_total` increases by one for that op and error label
