# k8s-browser-check Specification

## Purpose

`devops k8s browser-check` tests a running browser server: it loads public pages, reaches no internal address, and lets no public page connect to it on loopback.

## Requirements

### Requirement: Dry run
The command SHALL list each call that it would make, and MUST start no process, no browser driver and no Job with `--dry-run`.

#### Scenario: The plan
- **WHEN** a person runs `devops k8s browser-check --dry-run`
- **THEN** the output lists the Job create, the log follow, the exit code read and the label probe pod calls, and makes no request

### Requirement: A public page loads
The command SHALL load a public page through the browser server of Service `browser` in namespace `research`, and MUST fail unless the page answers HTTP 200.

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

### Requirement: In-cluster Job replaces the port-forward
`devops k8s browser-check` SHALL run the browser checks in a Job in namespace `devops` whose pod carries the label `browser-client: "true"`, and MUST NOT start a port-forward.

#### Scenario: The command creates the check Job
- **WHEN** the command runs with the Kubernetes API faked
- **THEN** the fake records a Job create whose pod carries the browser client label, and the process seam records no port-forward call

### Requirement: The check Job uses the CronJob template
The check Job SHALL use the pod template of CronJob `devops-cli` in namespace `devops`, and SHALL run the container args `k8s browser-check --in-cluster`.

#### Scenario: The Job comes from the CronJob template
- **WHEN** the command creates the check Job
- **THEN** the Job image and the pod settings equal those of CronJob `devops-cli`

### Requirement: A pod with no browser client label is refused
The command SHALL probe TCP 3000 of the browser Service from a pod that carries no `browser-client` label, and SHALL exit 1 when that connect succeeds. The message `browser_check_label_probe_failed` and the help of `devops k8s browser-check` SHALL say that the egress policies of namespace `devops` select the pods that reach the browser server.

#### Scenario: The unlabeled pod is refused
- **WHEN** the probe pod opens the connection
- **THEN** the command exits 1 when the connect opens, and the check passes only when no connection opens

#### Scenario: The failure message and the help name the egress policies
- **WHEN** the probe pod opens the connection, and a person runs `devops k8s browser-check --help`
- **THEN** the failure message and the help say that the egress policies of namespace `devops` select the pods that reach the browser server, which `tests/commands/k8s/test_k8s_browser_check.py` asserts offline

### Requirement: A failed check exits 1
`devops k8s browser-check` SHALL exit 1 when the check Job fails or the label probe opens a connection.

#### Scenario: The command exits 1 on a failed check
- **WHEN** the check Job exits non-zero or the label probe connects
- **THEN** the command exits 1 and names the failed check

### Requirement: The check pod reads the browser Service
The check Job pod SHALL run the checks against the browser Service of namespace `research` through the option `--in-cluster`, and SHALL take no server address from the command line.

#### Scenario: The in-cluster mode loads the browser Service
- **WHEN** the pod runs the command in the in-cluster mode
- **THEN** each check loads its page through the browser Service and the command starts no Job

### Requirement: The `--local-port` option is gone
The option `--local-port` MUST NOT exist. The command SHALL take no local port.

#### Scenario: The local port option is refused
- **WHEN** a person runs the command with the local port option
- **THEN** the command refuses the unknown option and exits 2

### Requirement: One context reaches the Job and the label probe
`devops k8s browser-check` SHALL resolve the context one time: the option `--context`, else the configured context. It SHALL give the result to the check Job and to the label probe.

#### Scenario: No option
- **WHEN** the command runs with no `--context` and the configuration names a context
- **THEN** the Job connects to that context and each kubectl call of the label probe has `--context` with it
