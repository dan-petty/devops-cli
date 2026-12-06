## MODIFIED Requirements

### Requirement: All findings are reported
`devops k8s check` SHALL execute all five checks and print every finding before exiting 1.

#### Scenario: Two findings
- **WHEN** a tree has an unsent metric series and a missing Secret row
- **THEN** the output names both findings and the command exits 1

## ADDED Requirements

### Requirement: Product alerts have Alerting rows
`devops k8s check` SHALL inspect the product alert rules under `monitoring/prometheus-rules-values.yaml` of the product root (from `--product-dir` or default resolution) and the `## Alerting` table of the adjacent `k8s/README.md`, and SHALL report every active `alert` rule whose name does not appear in column `Alert` of the `## Alerting` table before exiting 1.

#### Scenario: Missing product alert row
- **WHEN** `prometheus-rules-values.yaml` defines an active `alert` rule absent from column `Alert` of the `## Alerting` table in `k8s/README.md`
- **THEN** `devops k8s check` exits 1 and prints a finding naming the missing alert and `README.md` path

#### Scenario: Missing rules file with --product-dir
- **WHEN** `--product-dir` names a root with no `monitoring/prometheus-rules-values.yaml`
- **THEN** `devops k8s check` exits 1 and prints a finding naming the missing rules file

#### Scenario: Missing rules file with default resolution
- **WHEN** no `--product-dir` is given and the resolved product root has no rules file
- **THEN** the check uses the product root of the repository checkout of the CLI, and skips the alert check when that root has no rules file
