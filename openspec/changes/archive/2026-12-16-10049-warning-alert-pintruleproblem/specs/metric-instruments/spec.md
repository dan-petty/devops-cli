# Spec Delta

## ADDED Requirements

### Requirement: Row useful counter starts at zero
Each `resolve` or `split` row run, in `plan` mode and live, SHALL create the zero children of `devops_cli_roadmap_row_useful_total` for its row and both `useful` values before the first count of that run.

#### Scenario: A live run has no item of its own due
- **WHEN** a test calls the useful measure of a row with the write flag set and a store that holds no item whose 7 days ended, and reads the exporter
- **THEN** the exporter holds a `devops_cli_roadmap_row_useful_total` sample with the value 0 for that row and `useful="true"` and a sample with the value 0 for that row and `useful="false"`

#### Scenario: A plan run starts the series and counts nothing
- **WHEN** a test calls the useful measure of the `resolve` row with the write flag clear, or runs the `split` row in plan mode, and reads the exporter
- **THEN** the exporter holds the two samples with the value 0 and no sample with another value, and no item gets a mark

#### Scenario: A live run counts an item after the zero samples
- **WHEN** a test calls the useful measure of a row with the write flag set and a store that holds one item whose 7 days ended, and reads the exporter
- **THEN** the exporter holds the two samples with the value 0 and one sample with the value 1 for the `useful` value of that item
