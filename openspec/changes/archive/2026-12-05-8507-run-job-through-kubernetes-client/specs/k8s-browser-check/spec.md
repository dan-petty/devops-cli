## MODIFIED Requirements

### Requirement: In-cluster Job replaces the port-forward
`devops k8s browser-check` SHALL run the browser checks in a Job in namespace `devops` whose pod carries the label `browser-client: "true"`, and MUST NOT start a port-forward.

#### Scenario: The command creates the check Job
- **WHEN** the command runs with the Kubernetes API faked
- **THEN** the fake records a Job create whose pod carries the browser client label, and the process seam records no port-forward call

## ADDED Requirements

### Requirement: One context reaches the Job and the label probe
`devops k8s browser-check` SHALL resolve the context one time: the option `--context`, else the configured context. It SHALL give the result to the check Job and to the label probe.

#### Scenario: No option
- **WHEN** the command runs with no `--context` and the configuration names a context
- **THEN** the Job connects to that context and each kubectl call of the label probe has `--context` with it
