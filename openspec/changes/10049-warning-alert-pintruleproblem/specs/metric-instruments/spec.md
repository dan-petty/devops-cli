# Spec Delta

## ADDED Requirements

### Requirement: Row useful counter starts at zero
A live `resolve` or `split` row run SHALL create the zero children of `devops_cli_roadmap_row_useful_total` for its row and both `useful` values before the first count of that run.

#### Scenario: A live resolve run has no item of its own due
- **WHEN** a test calls the useful measure of the `resolve` row with the write flag set and a store that holds no item whose 7 days ended, and reads the exporter
- **THEN** the exporter holds a `devops_cli_roadmap_row_useful_total` sample with the value 0 for `row="resolve"` and `useful="true"` and a sample with the value 0 for `row="resolve"` and `useful="false"`

#### Scenario: A live split run has no item of its own due
- **WHEN** a test calls the useful measure of the `split` row with the write flag set and a store that holds no item whose 7 days ended, and reads the exporter
- **THEN** the exporter holds a `devops_cli_roadmap_row_useful_total` sample with the value 0 for `row="split"` and `useful="true"` and a sample with the value 0 for `row="split"` and `useful="false"`

#### Scenario: A live run counts an item after the zero samples
- **WHEN** a test calls the useful measure of a row with the write flag set and a store that holds one item whose 7 days ended, and reads the exporter
- **THEN** the exporter holds the two samples with the value 0 and one sample with the value 1 for the `useful` value of that item

#### Scenario: A plan run creates no series
- **WHEN** a test calls the useful measure of a row with the write flag clear and reads the exporter
- **THEN** the exporter holds no `devops_cli_roadmap_row_useful_total` sample
