## ADDED Requirements

### Requirement: The due table holds no incident cluster row

`DEFAULT_DUE_TABLE` SHALL hold the row `incident` and no row `incident_cluster`, and `build_stub_table` SHALL hold no entry `incident_cluster`.

#### Scenario: The rows of the due table

- **WHEN** the test `test_due_table_holds_incident_and_no_incident_cluster_row` reads the rows of `DEFAULT_DUE_TABLE` and of `build_stub_table` with a runner named `incident_cluster`
- **THEN** the due table holds `incident` and no `incident_cluster`, and the stub table holds no `incident_cluster`
