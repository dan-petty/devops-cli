# Spec Delta

## MODIFIED Requirements

### Requirement: Dashboard series are product series

`devops k8s check` SHALL report each `devops_cli_` series queried by a non-Loki dashboard panel under `monitoring/dashboards/` that no declared product instrument or service metric constant sends. A `devops_cli_` that follows a letter, a digit, `_` or `:` is part of a longer name, such as a label name, and SHALL NOT count as a series name.

#### Scenario: Declared series passes

- **WHEN** a tree dashboard queries declared `devops_cli_` series
- **THEN** the check reports no finding for that dashboard

#### Scenario: A label name that holds devops_cli_ is not a series

- **WHEN** a tree dashboard `expr` reads the label `label_roadmap_devops_cli_item` and the unsent series `devops_cli_not_sent_total`
- **THEN** `devops k8s check --k8s-dir <tree>` exits 1, names `devops_cli_not_sent_total`, and names no `devops_cli_item`
