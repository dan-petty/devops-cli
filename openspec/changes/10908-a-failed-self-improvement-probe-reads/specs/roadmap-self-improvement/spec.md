# Spec Delta

## ADDED Requirements

### Requirement: The self-improvement probe records a failed read as an error
The self-improvement probe SHALL record each failed Prometheus retention, ConfigMap change or Loki read as an entry with `status` `error`, the probe name (`prometheus`, `configmap` or `loki`) and the first line of the `DevOpsCLIError` message. It SHALL set the measurement of the failed probe to `None`, continue the other probes, and add no error entry when a read succeeds.

#### Scenario: Prometheus retention query raises DevOpsCLIError
- **WHEN** a test calls `_probe_retention_and_config` with a Prometheus query function that raises `DevOpsCLIError("prometheus down")` for the retention query
- **THEN** the probe result has an error entry with status `error`, probe `prometheus` and message `prometheus down`, and its Prometheus lowest timestamp is `None`

#### Scenario: ConfigMap read raises DevOpsCLIError
- **WHEN** a test calls `_probe_retention_and_config` with a Prometheus query function that returns a lowest timestamp for the retention query and raises `DevOpsCLIError("configmap denied")` for the ConfigMap query, with a review namespace
- **THEN** the probe result has an error entry with status `error`, probe `configmap` and message `configmap denied`, and its ConfigMap change count is `None`, not `0`

#### Scenario: Loki query raises DevOpsCLIError
- **WHEN** a test calls `_probe_retention_and_config` with a Loki query function that raises `DevOpsCLIError("loki down")`
- **THEN** the probe result has an error entry with status `error`, probe `loki` and message `loki down`, and its Loki probe value is `None`

#### Scenario: All probes succeed
- **WHEN** a test calls `_probe_retention_and_config` with query functions that return a lowest timestamp, a ConfigMap count of 2 and a Loki value, with a review namespace
- **THEN** the probe result holds the measured timestamp, count `2` and Loki value, and its error list is empty

#### Scenario: A failed ConfigMap count adds no live-configmap row or config flag
- **WHEN** `evaluate_self_improvement` runs with a ConfigMap query that raises `DevOpsCLIError`, and a linked item is present
- **THEN** the review stores the `configmap` error entry, its `config_changes` holds no `live-configmap` row, and the effect row has no `config changed` flag

### Requirement: The self-improvement section renders probe errors
The review data SHALL store the probe error entries in `probe_errors` of `SelfImprovementReview`. The rendered self-improvement section SHALL show each entry in a `Probe errors` table with its status, probe name and reason.

#### Scenario: The rendered section shows a probe error
- **WHEN** a test renders the review page from data whose `self_improvement.probe_errors` holds an entry with status `error`, probe `prometheus` and message `prometheus down`
- **THEN** the HTML holds a `Probe errors` table with `error`, `prometheus` and `prometheus down`

#### Scenario: No probe errors adds no table
- **WHEN** a test renders the review page from data whose `self_improvement.probe_errors` is empty
- **THEN** the HTML holds no `Probe errors` table
