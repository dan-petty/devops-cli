## REMOVED Requirements

### Requirement: A scan that did not run fails the audit
**Reason**: Polaris replaces Popeye (#7872).
**Migration**: The added requirement of this change names Polaris.

## RENAMED Requirements

- FROM: `### Requirement: Popeye runs in the sandbox with the kube-api profile`
- TO: `### Requirement: Polaris runs in the sandbox with the kube-api profile`

## MODIFIED Requirements

### Requirement: Polaris runs in the sandbox with the kube-api profile
`devops k8s audit` SHALL run Polaris in `SandboxToolExecutor`, from a new empty directory, with the network profile `kube-api` for the current context. No option SHALL run Polaris outside the sandbox. The command SHALL show each finding with the ID of its check.

#### Scenario: An audit on a host that can start the sandbox
- **WHEN** `devops k8s audit` runs and Polaris reports failed checks
- **THEN** the command that starts Polaris starts `kubectl proxy` outside bubblewrap and Polaris in bubblewrap with `--unshare-all`, in an empty directory
- **AND** the command shows the findings with their check IDs and exits 0

## ADDED Requirements

### Requirement: An audit passes only when the scan ran
`devops k8s audit` SHALL report a pass only when Polaris ran and found nothing. When Polaris did not run, the command SHALL say that the audit did not run, with the status and the reason, report no pass, and exit 1.

#### Scenario: Polaris runs and finds nothing
- **WHEN** `devops k8s audit` runs and Polaris reports no failed check
- **THEN** the command reports the pass and exits 0

#### Scenario: A host that cannot start the sandbox
- **WHEN** `devops k8s audit` runs on a host whose kernel refuses bubblewrap a user namespace
- **THEN** the command says that the audit did not run, with the status `coverage_gap` and the cause, reports no pass, and exits 1

#### Scenario: Polaris cannot read the cluster
- **WHEN** Polaris exits 1 with no report, as when RBAC forbids a list request
- **THEN** the command reports no pass and exits 1
