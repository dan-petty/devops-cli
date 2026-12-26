## MODIFIED Requirements

### Requirement: A backlog makes a row due at its backlog interval
While the queue that the last round of a row recorded holds `roadmap.<row>.backlog_threshold` or more items, the row SHALL be due at `roadmap.<row>.backlog_interval_minutes`. A queue below the threshold, a row with no recorded queue, and a section in which one of the two settings is empty SHALL keep `interval_minutes`. For `alternatives`, the count of `roadmap-alternatives/selection` SHALL replace a smaller queue. The settings SHALL refuse a `backlog_interval_minutes` above `interval_minutes`.

#### Scenario: A queue at the threshold uses the backlog interval
- **WHEN** The record holds a stage queue of 50, the threshold is 50 and the backlog interval is 13 minutes, and a test runs a dry round 13 minutes and 12 minutes after the last success of stage.
- **THEN** The round at 13 minutes lists stage, and the round at 12 minutes does not.

#### Scenario: A queue below the threshold keeps the interval
- **WHEN** The record holds a stage queue of 49 with the same settings, and a test runs a dry round 36 minutes and 37 minutes after the last success of stage.
- **THEN** The round at 36 minutes does not list stage, and the round at 37 minutes lists it.

#### Scenario: A backlog interval above the interval is refused
- **WHEN** A test sets `roadmap.stage.backlog_interval_minutes` to 40 while `roadmap.stage.interval_minutes` is 37.
- **THEN** The settings raise a validation error that names `backlog_interval_minutes`.
