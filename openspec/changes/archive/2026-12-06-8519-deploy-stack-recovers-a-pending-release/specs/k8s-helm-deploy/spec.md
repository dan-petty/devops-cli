## MODIFIED Requirements

### Requirement: Release status inspection and recovery
Before `helm upgrade --install`, the deployment process SHALL read the pending releases of each namespace with one `helm list -n <namespace> --pending -o json` call, and SHALL use that result for each release of the namespace. A `pending-install` release SHALL be uninstalled with `helm uninstall --wait --cascade foreground`. A `pending-upgrade` or `pending-rollback` release SHALL be rolled back with `helm rollback`. Each recovery command SHALL carry `--timeout <T>`.

#### Scenario: One read for each namespace
- **WHEN** `devops k8s deploy-stack` deploys two releases of one namespace
- **THEN** it runs one `helm list -n <namespace> --pending -o json` call for that namespace, before the first `helm upgrade --install` of the run

#### Scenario: Pending install release is uninstalled
- **WHEN** `helm list -n <namespace> --pending -o json` reports a release with status `pending-install`
- **THEN** the system runs `helm uninstall <release> -n <namespace> --wait --cascade foreground --timeout <T>` before the `helm upgrade --install` of that release

#### Scenario: Pending upgrade release is rolled back
- **WHEN** `helm list -n <namespace> --pending -o json` reports a release with status `pending-upgrade`
- **THEN** the system runs `helm rollback <release> -n <namespace> --timeout <T>` before the `helm upgrade --install` of that release

#### Scenario: Pending rollback release is rolled back
- **WHEN** `helm list -n <namespace> --pending -o json` reports a release with status `pending-rollback`
- **THEN** the system runs `helm rollback <release> -n <namespace> --timeout <T>` before the `helm upgrade --install` of that release

#### Scenario: No pending release runs no recovery
- **WHEN** `helm list -n <namespace> --pending -o json` prints `[]` for each namespace of the selection
- **THEN** the run starts no `helm rollback` and no `helm uninstall`, and it runs the `helm upgrade --install` of each release

#### Scenario: A failed rollback stops the deployment
- **WHEN** the pending release has status `pending-upgrade` and the `helm rollback` command exits non-zero
- **THEN** `devops k8s deploy-stack` exits 1 with one error line that names the release, and it runs no `helm upgrade --install` for that release

#### Scenario: A failed uninstall stops the deployment
- **WHEN** the pending release has status `pending-install` and the `helm uninstall` command exits non-zero
- **THEN** `devops k8s deploy-stack` exits 1 with one error line that names the release, and it runs no `helm upgrade --install` for that release

#### Scenario: The list read fails
- **WHEN** `helm list -n <namespace> --pending -o json` exits non-zero, prints no output, or prints JSON that is not a list
- **THEN** `devops k8s deploy-stack` exits 1 with one error line that names the namespace, and it runs no `helm upgrade --install`

## ADDED Requirements

### Requirement: Helm operation time limit
`devops k8s deploy-stack` SHALL accept `--timeout` only as a Go duration of more than zero, and SHALL give each `helm upgrade`, `helm rollback` and `helm uninstall` child process a timeout of three times the value of `--timeout` plus 120 seconds.

#### Scenario: A refused timeout value
- **WHEN** `devops k8s deploy-stack` runs with `--timeout 0`, `--timeout -5m` or `--timeout nope`
- **THEN** it exits 2 with a usage error that names the option, before it starts any child process

#### Scenario: Helm gets Go duration units only
- **WHEN** `devops k8s deploy-stack --timeout 1d` runs
- **THEN** each `helm upgrade --install`, `helm rollback` and `helm uninstall` command that carries `--timeout` carries `--timeout 24h`, and no Helm command carries a unit that Go refuses

#### Scenario: The default timeout bounds each child
- **WHEN** `devops k8s deploy-stack` runs with the default `--timeout 10m`
- **THEN** the timeout of each `helm upgrade`, `helm rollback` and `helm uninstall` child process is 1,920 s
