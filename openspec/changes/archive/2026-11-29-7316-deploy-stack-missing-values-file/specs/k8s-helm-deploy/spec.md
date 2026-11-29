## ADDED Requirements

### Requirement: Stack commands refuse an environment tree missing an Application values file
Both `devops k8s deploy-stack` and `devops k8s teardown-stack` (in dry-run and real modes) SHALL validate every Argo CD Application chart source in `EnvironmentTree.application_dirs` before collecting targets or running kubectl or helm, and MUST raise `ConfigurationError` naming every missing values file inside `EnvironmentTree.root`.

#### Scenario: Missing in-tree values files in dry run and real mode
- **WHEN** Application chart sources name two absent values files under the environment tree and a test runs `deploy-stack` or `teardown-stack` with or without `--dry-run`
- **THEN** the command stops with `ConfigurationError`, names both absent paths, and runs no kubectl or helm call

### Requirement: Outside-tree and non-origin values files are skipped offline
The values-file check SHALL skip any values file resolving outside `EnvironmentTree.root` or referencing a non-origin `$<ref>` source without fetching external repositories.

#### Scenario: Absent outside path and non-origin ref pass with present in-tree file
- **WHEN** Application chart sources name an absent `$other/helm/values.yaml`, an absent path outside the environment tree root, and a present in-tree values file
- **THEN** the values-file check passes without error and without fetching any external repository
