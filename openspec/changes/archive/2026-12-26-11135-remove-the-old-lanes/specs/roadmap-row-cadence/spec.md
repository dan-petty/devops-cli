## RENAMED Requirements

- FROM: `### Requirement: The metrics row reads its interval from its settings`
- TO: `### Requirement: The metrics row has a fixed interval`

## MODIFIED Requirements

### Requirement: The metrics row has a fixed interval
The row `metrics` of `DEFAULT_DUE_TABLE` SHALL be due 13 minutes after its last success, and no setting SHALL change this time. A sweep SHALL NOT run the row: CronWorkflow `roadmap-metrics` starts the metrics job by its schedule. The row counts no queue.

#### Scenario: The row is due after 13 minutes
- **WHEN** a test runs a dry round 13 minutes and 12 minutes after the last success of metrics
- **THEN** the round at 13 minutes lists metrics, and the round at 12 minutes does not
