# Spec delta: github-settings-drift

## ADDED Requirements

### Requirement: A drift check sets the gauge of its root
`devops tf drift` SHALL set the gauge `devops_cli_tf_drift_changes` with the labels `repo` and `stack` to the number of drifted resources and changed outputs that it counts, zero included. It SHALL set the gauge only for a root that `tf.stacks` names with its `repo`, and SHALL set nothing when it exits 1.

#### Scenario: A drift and a later clean check
- **WHEN** a check of the root `tf/example` of example-org/settings counts one drifted resource and one changed output, and a later check finds only a change of `etag`
- **THEN** the gauge of `repo="example-org/settings"` and `stack="tf/example"` is 2 and then 0

#### Scenario: A failed check
- **WHEN** a check finds a drifted resource, and a `check` block of the plan has the status `fail`
- **THEN** the command exits 1 and sets no gauge

### Requirement: Alert rule on a drift of a root
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define the warning alert `GitHubSettingsDrift`, which fires for each root whose last value of `devops_cli_tf_drift_changes{job="github-settings-drift"}` in the last 2 days is above 0. The alert SHALL name the root, and a later value of 0 SHALL end it. The drift command of the WorkflowTemplate SHALL have one `service.instance.id` for each root.

#### Scenario: A drift fires until a later check finds none
- **WHEN** `promtool` evaluates a root with the value 2 and, 24 hours later, the value 0
- **THEN** `GitHubSettingsDrift` fires for this root before the second value, names the root, and is quiet after it

#### Scenario: A root with no drift and a workstation
- **WHEN** `promtool` evaluates a root with the value 0, and a value of 2 with `job="devops-cli"`
- **THEN** no alert fires for either
