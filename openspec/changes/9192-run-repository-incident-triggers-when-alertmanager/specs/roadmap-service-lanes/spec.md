# Spec delta: roadmap-service-lanes

## ADDED Requirements

### Requirement: The incident cluster row is a row of its own

`DEFAULT_DUE_TABLE` SHALL hold the row `incident_cluster` beside `incident`, with the cadence of `roadmap.incident`, and `build_stub_table` SHALL hold an entry for it.

#### Scenario: The due table holds the cluster row

- **WHEN** a test reads the rows of `DEFAULT_DUE_TABLE`
- **THEN** `incident_cluster` follows `incident`, and the cadence of each of the two rows returns the section `roadmap.incident`

#### Scenario: A stub table runs the cluster row only when a test asks for it

- **WHEN** a test calls `build_stub_table()` with no runner, and then with a runner named `incident_cluster`
- **THEN** the first table holds no `incident_cluster` row and the second holds one
