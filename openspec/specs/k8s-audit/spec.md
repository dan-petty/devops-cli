# k8s-audit Specification

## Purpose
The `devops k8s audit` command checks the resources of the current Kubernetes cluster with Polaris in the tool sandbox, reports what Polaris found, and fails when Polaris did not run.

## Requirements

### Requirement: Polaris runs in the sandbox with the kube-api profile
`devops k8s audit` SHALL run Polaris in `SandboxToolExecutor`, from a new empty directory, with the network profile `kube-api` for the current context. No option SHALL run Polaris outside the sandbox. The command SHALL show each finding with the ID of its check.

#### Scenario: An audit on a host that can start the sandbox
- **WHEN** `devops k8s audit` runs and Polaris reports failed checks
- **THEN** the command that starts Polaris starts `kubectl proxy` outside bubblewrap and Polaris in bubblewrap with `--unshare-all`, in an empty directory
- **AND** the command shows the findings with their check IDs and exits 0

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

### Requirement: An audit reads the Polaris config of the environment repository
`devops k8s audit` SHALL find the environment tree from `--k8s-dir`, else from the project profiles, as `devops k8s lint` does. When the repository that holds the tree has `.polaris.yaml`, the command SHALL run Polaris with `--config <file> --merge-config`, bind the file read-only in the sandbox, and name the file. With no environment tree or no such file, the command SHALL run Polaris with no `--config`.

#### Scenario: A repository with a config file
- **WHEN** the repository of the environment tree holds `.polaris.yaml` and `devops k8s audit` runs
- **THEN** Polaris runs with `--config` of that file and `--merge-config`, the sandbox binds the file read-only, and the command names it

#### Scenario: No config file or no environment tree
- **WHEN** the repository of the tree holds no `.polaris.yaml`, or no source gives an environment tree
- **THEN** Polaris runs with no `--config`

#### Scenario: A dry run
- **WHEN** `devops k8s audit --dry-run` runs for a repository with a config file
- **THEN** the planned command names the file and `--merge-config`
