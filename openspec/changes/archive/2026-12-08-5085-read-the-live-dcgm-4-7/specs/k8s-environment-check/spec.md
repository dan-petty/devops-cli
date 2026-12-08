# Spec Delta

## MODIFIED Requirements

### Requirement: Dashboard panel cases run through promtool

When `monitoring/dashboards/llm-stack.json` or `monitoring/dashboards/devops-roadmap-service.json` exists in the tree, `devops k8s check` SHALL build its `promtool test rules` file and run `promtool test rules`, reporting each panel and promtool output on failure. It SHALL report a finding, and run no promtool, for a case whose `expr` is not the `expr` of its panel target.

#### Scenario: Promtool failure

- **WHEN** `promtool test rules` exits 1 for the generated rule file
- **THEN** `devops k8s check --k8s-dir <tree>` exits 1 and prints the dashboard, panel names, and promtool output

#### Scenario: A case that is not the query of its panel

- **WHEN** the case of the panel `GPU SM Activity and Occupancy` refId `A` in the tree gives an `expr` that is not the `expr` of that target
- **THEN** `devops k8s check --k8s-dir <tree>` exits 1, prints the dashboard, the panel title and the refId, and runs no promtool
