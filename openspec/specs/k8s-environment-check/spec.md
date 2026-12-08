# k8s-environment-check Specification

## Purpose

How `devops k8s check` validates a Kubernetes environment tree with devops-cli product data: declared `devops_cli_` metrics, the implement failure-class taxonomy, dashboard panel promtool cases, and `cluster-secrets.toml` Secret rows.

## Requirements

### Requirement: Command checks an environment tree
The CLI SHALL provide `devops k8s check` to inspect the environment tree named by `--k8s-dir` (or resolved from project configuration) and exit 1 when any check reports a finding.

#### Scenario: Finding exits 1
- **WHEN** `devops k8s check --k8s-dir <tree>` runs on a temporary tree with a dashboard that queries `devops_cli_missing_total`
- **THEN** the command exits 1 and prints the dashboard path and `devops_cli_missing_total`

### Requirement: Dashboard series are product series

`devops k8s check` SHALL report each `devops_cli_` series queried by a non-Loki dashboard panel under `monitoring/dashboards/` that no declared product instrument or service metric constant sends. A `devops_cli_` that follows a letter, a digit, `_` or `:` is part of a longer name, such as a label name, and SHALL NOT count as a series name.

#### Scenario: Declared series passes

- **WHEN** a tree dashboard queries declared `devops_cli_` series
- **THEN** the check reports no finding for that dashboard

#### Scenario: A label name that holds devops_cli_ is not a series

- **WHEN** a tree dashboard `expr` reads the label `label_roadmap_devops_cli_item` and the unsent series `devops_cli_not_sent_total`
- **THEN** `devops k8s check --k8s-dir <tree>` exits 1, names `devops_cli_not_sent_total`, and names no `devops_cli_item`

### Requirement: Failure classes are in the taxonomy
`devops k8s check` SHALL report each `class` label matcher value on `devops_cli_service_implement_failures_total` under `monitoring/` that is not in `FailureClass`.

#### Scenario: Unknown failure class
- **WHEN** a rule or panel under `monitoring/` matches an unknown failure class
- **THEN** the command exits 1 and prints the file path and unknown class

### Requirement: Dashboard panel cases run through promtool

When `monitoring/dashboards/llm-stack.json` or `monitoring/dashboards/devops-roadmap-service.json` exists in the tree, `devops k8s check` SHALL build its `promtool test rules` file and run `promtool test rules`, reporting each panel and promtool output on failure. It SHALL report a finding, and run no promtool, for a case whose `expr` is not the `expr` of its panel target.

#### Scenario: Promtool failure

- **WHEN** `promtool test rules` exits 1 for the generated rule file
- **THEN** `devops k8s check --k8s-dir <tree>` exits 1 and prints the dashboard, panel names, and promtool output

#### Scenario: A case that is not the query of its panel

- **WHEN** the case of the panel `GPU SM Activity and Occupancy` refId `A` in the tree gives an `expr` that is not the `expr` of that target
- **THEN** `devops k8s check --k8s-dir <tree>` exits 1, prints the dashboard, the panel title and the refId, and runs no promtool

### Requirement: Secret references have rows
`devops k8s check` SHALL run `check_secret_key_refs` against the tree and its `cluster-secrets.toml` and report every `secretKeyRef` key that has no row in its Secret.

#### Scenario: Missing Secret row
- **WHEN** a manifest in the tree references a `secretKeyRef` key absent from `cluster-secrets.toml` and `CLUSTER_SECRETS`
- **THEN** the command exits 1 and prints the manifest path, Secret ref, and key

### Requirement: All findings are reported
`devops k8s check` SHALL execute all five checks and print every finding before exiting 1.

#### Scenario: Two findings
- **WHEN** a tree has an unsent metric series and a missing Secret row
- **THEN** the output names both findings and the command exits 1

### Requirement: Clean tree passes
`devops k8s check` SHALL exit 0 and print no finding line when all checks pass.

#### Scenario: Clean tree
- **WHEN** a tree has only declared series, listed failure classes, passing promtool panel cases, and valid Secret rows
- **THEN** the command exits 0 and prints no finding line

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
