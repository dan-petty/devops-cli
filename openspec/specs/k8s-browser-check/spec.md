# k8s-browser-check Specification

## Purpose

`devops k8s browser-check` tests a running browser server: it loads public pages, reaches no internal address, and lets no public page connect to it on loopback.

## Requirements

### Requirement: Dry run
The command SHALL list each call that it would make and MUST start no process and no browser driver with `--dry-run`.

#### Scenario: The plan
- **WHEN** a person runs `devops k8s browser-check --dry-run`
- **THEN** the output lists the port-forward and each check with a role in place of each internal address

### Requirement: A public page loads
The command SHALL load a public page through a local port-forward to Service `browser` in namespace `research`, and MUST fail unless the page answers HTTP 200.

#### Scenario: No browser
- **WHEN** the server gives no browser
- **THEN** each check fails and the command exits non-zero

### Requirement: No internal address is reached
The command SHALL load the metadata address, the Kubernetes API and the roadmap Service with no certificate check. A check MUST pass only when the network stops the connect. An answer of any status, and any other failure, SHALL fail the check.

#### Scenario: A blocked target
- **WHEN** the load of a target times out or its connect is refused
- **THEN** the check of that target passes

#### Scenario: A target that answers
- **WHEN** the Kubernetes API answers with HTTP 403
- **THEN** the check of that target fails

#### Scenario: A name that does not resolve
- **WHEN** the load of a target fails because its name does not resolve
- **THEN** the check of that target fails as not proven

### Requirement: No public page connects to the server on loopback
The command SHALL try, from the script of a public page over `http` and over `https`, to open a WebSocket to the server on each loopback name, and MUST fail when one opens. It MUST also try from a page on loopback, and fail when that socket does not open.

#### Scenario: A public page opens the socket
- **WHEN** the script of a public page opens the socket
- **THEN** the command exits non-zero and names that check

#### Scenario: The control fails
- **WHEN** the page on loopback cannot open the socket
- **THEN** the command exits non-zero, because the probe proves nothing

### Requirement: Roles in the output
The output SHALL name each internal target by a role, never by an address or a host name.

#### Scenario: Report rows
- **WHEN** the checks run
- **THEN** each internal target appears as a role such as `<kubernetes-api>`
