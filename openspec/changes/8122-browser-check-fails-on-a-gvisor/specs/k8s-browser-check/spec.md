## ADDED Requirements

### Requirement: In-cluster Job replaces the port-forward
`devops k8s browser-check` SHALL run the browser checks in a Job in namespace `devops` whose pod carries the label `browser-client: "true"`, and MUST NOT start a port-forward.

#### Scenario: The command creates the check Job
- **WHEN** the command runs with the kubectl process seam
- **THEN** the seam records a Job create whose pod carries the browser client label and records no port-forward call

### Requirement: The check Job uses the CronJob template
The check Job SHALL use the pod template of CronJob `devops-cli` in namespace `devops`, and SHALL run the container args `k8s browser-check --in-cluster`.

#### Scenario: The Job comes from the CronJob template
- **WHEN** the command creates the check Job
- **THEN** the Job image and the pod settings equal those of CronJob `devops-cli`

### Requirement: A pod with no browser client label is refused
The command SHALL probe TCP 3000 of the browser Service from a pod that carries no `browser-client` label, and SHALL exit 1 when that connect succeeds.

#### Scenario: The unlabeled pod is refused
- **WHEN** the probe pod opens the connection
- **THEN** the command exits 1 when the connect opens, and the check passes only when no connection opens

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

## MODIFIED Requirements

### Requirement: A public page loads
The command SHALL load a public page through the browser server of Service `browser` in namespace `research`, and MUST fail unless the page answers HTTP 200.

#### Scenario: No browser
- **WHEN** the server gives no browser
- **THEN** each check fails and the command exits non-zero

### Requirement: Dry run
The command SHALL list each call that it would make, and MUST start no process, no browser driver and no Job with `--dry-run`.

#### Scenario: The plan
- **WHEN** a person runs `devops k8s browser-check --dry-run`
- **THEN** the output lists the Job create, the log follow, the exit code read and the label probe pod calls, and makes no request
