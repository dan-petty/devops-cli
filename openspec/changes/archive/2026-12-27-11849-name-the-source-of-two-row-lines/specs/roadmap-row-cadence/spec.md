## REMOVED Requirements

### Requirement: The round logs and sends the queue and the interval in use

**Reason**: The rows run in a sweep, where no log holds the line (#11849). The two gauges hold both values.

**Migration**: Read `devops_cli_roadmap_row_queue_items` and `devops_cli_roadmap_row_interval_seconds` by `repo` and `row`.

## ADDED Requirements

### Requirement: The round sends the queue and the interval in use
After a row with a cadence succeeds and gives its queue, the round SHALL send the gauge `devops_cli_roadmap_row_queue_items` with the queue and the gauge `devops_cli_roadmap_row_interval_seconds` with the interval in seconds that this queue gives, both with the attributes `repo` and `row`. It SHALL log no line for the two values.

#### Scenario: A backlog round sends the backlog interval
- **WHEN** The stage threshold is 50 and the backlog interval is 13 minutes, and a stage row that gives a queue of 177 succeeds.
- **THEN** The gauges hold 177 and 780 under `repo` and `row` `stage`.
