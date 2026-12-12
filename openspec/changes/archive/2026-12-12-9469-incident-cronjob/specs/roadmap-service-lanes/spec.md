# Spec delta: roadmap-service-lanes

## REMOVED Requirements

### Requirement: The incident cluster row is a row of its own
**Reason**: CronJob `roadmap-incident` runs the cluster triggers outside the Service rounds, so an outage of `valkey-roadmap` or of the Service cannot stop them (#9469, ADR 0069).
**Migration**: Run `devops roadmap step incident`. The capability `roadmap-incident` holds its requirements, and the added requirement "The due table holds no incident cluster row" holds the row set.

## ADDED Requirements

### Requirement: The due table holds no incident cluster row

`DEFAULT_DUE_TABLE` SHALL hold the row `incident` and no row `incident_cluster`, and `build_stub_table` SHALL hold no entry `incident_cluster`.

#### Scenario: The rows of the due table

- **WHEN** the test `test_due_table_holds_incident_and_no_incident_cluster_row` reads the rows of `DEFAULT_DUE_TABLE` and of `build_stub_table` with a runner named `incident_cluster`
- **THEN** the due table holds `incident` and no `incident_cluster`, and the stub table holds no `incident_cluster`
