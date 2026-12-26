# roadmap-row-cadence Specification

## Purpose
How often the Service runs the rows `intake`, `stage`, `refine` and `alternatives`: the interval of each row from its settings, and a shorter interval while the queue of the row holds a backlog, with the record, the log line and the gauges of that queue.

## Requirements

### Requirement: Each row reads its interval from its settings at each round
The rows `intake`, `stage`, `refine` and `alternatives` SHALL be due by the interval of `roadmap.<row>.interval_minutes`, which a round SHALL read from the settings at its start. The defaults SHALL be 29, 37, 7 and 239 minutes. The section `roadmap.refine` SHALL hold the settings of the refine row. A variable SHALL set each setting, such as `DEVOPS_CLI_ROADMAP_STAGE_INTERVAL_MINUTES`. A setting below 1 SHALL stop the settings from loading.

#### Scenario: The defaults are the old intervals
- **WHEN** A test loads the settings with no source that sets a cadence.
- **THEN** `interval_minutes` is 29 for intake, 37 for stage, 7 for refine and 239 for alternatives, and `backlog_interval_minutes` and `backlog_threshold` are empty in each section.

#### Scenario: A variable changes the interval of the next round
- **WHEN** A test sets `DEVOPS_CLI_ROADMAP_STAGE_INTERVAL_MINUTES` to 20 and runs a dry round 20 minutes and 19 minutes after the last success of stage.
- **THEN** The round at 20 minutes lists stage, and the round at 19 minutes does not.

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

### Requirement: The round keeps the last queue of each row
When a row with a cadence succeeds and its outcome holds a queue, the round SHALL write the queue to `queues.json` beside `schedule.json` and keep the queues of the other rows. A failed row and an outcome with no queue SHALL keep the last record. A `queues.json` that exists and cannot be read SHALL stop the round with `RoadmapRunError` that names the file, and no row SHALL run.

#### Scenario: A success records the queue
- **WHEN** A stage row that gives a queue of 177 succeeds in a round.
- **THEN** `queues.json` holds `{"stage": 177}`, and the next round uses the queue of 177.

#### Scenario: An unreadable record stops the round
- **WHEN** A test writes `{not json` to `queues.json` and runs a due round of a table with a stage row.
- **THEN** The round raises `RoadmapRunError` that names the file, and no row runs.

### Requirement: The round logs and sends the queue and the interval in use
After a row with a cadence succeeds and gives its queue, the round SHALL log one line that names the row, the repository, the queue and the minutes of the interval that the next round uses, and that names the threshold while the backlog rule applies. It SHALL send the gauge `devops_cli_roadmap_row_queue_items` with the queue and the gauge `devops_cli_roadmap_row_interval_seconds` with that interval in seconds, both with the attributes `repo` and `row`.

#### Scenario: A backlog round logs and sends the backlog interval
- **WHEN** The stage threshold is 50 and the backlog interval is 13 minutes, and a stage row that gives a queue of 177 succeeds.
- **THEN** The log names stage, the repository, 177 items, 13 minutes and the threshold 50, and the gauges hold 177 and 780 under `repo` and `row` `stage`.

### Requirement: The registry lists the gauges of the cadence
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_row_queue_items` as a gauge with the unit `1` and `devops_cli_roadmap_row_interval_seconds` as a gauge with the unit `s`, and `docs/TELEMETRY.md` SHALL list both.

#### Scenario: The registry and the document list the gauges
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs.
- **THEN** Both list `devops_cli_roadmap_row_queue_items` and `devops_cli_roadmap_row_interval_seconds` as gauges.

### Requirement: The metrics row reads its interval from its settings
The row `metrics` SHALL be due by `roadmap.metrics.interval_minutes`, which a round SHALL read from the settings at its start. The default SHALL be 13 minutes. The variable `DEVOPS_CLI_ROADMAP_METRICS_INTERVAL_MINUTES` SHALL set it, and a value below 1 SHALL stop the settings from loading. The row counts no queue, so the section SHALL hold no backlog setting.

#### Scenario: The default interval
- **WHEN** A test loads the settings with no source that sets `roadmap.metrics`.
- **THEN** `roadmap.metrics.interval_minutes` is 13, and `interval_minutes` is the only field of the section.

#### Scenario: A variable slows the metrics row
- **WHEN** A test sets `DEVOPS_CLI_ROADMAP_METRICS_INTERVAL_MINUTES` to 26 and runs a dry round 26 minutes and 25 minutes after the last success of metrics.
- **THEN** The round at 26 minutes lists metrics, and the round at 25 minutes does not.

### Requirement: Each runner gives its queue from the round listing
The runner of each of the four rows SHALL give the size of its queue in `JobOutcome.queue`, counted from the listings that its round reads, and SHALL send no request for the count. A runner that reads no listing, such as `fix_checks` in the mode `off`, SHALL give None.

#### Scenario: The fix_checks row in the mode off gives no queue
- **WHEN** `roadmap.fix_checks.mode` is `off` and the fix_checks runner runs.
- **THEN** Its outcome holds no queue.

### Requirement: Each row has a defined queue
The queue SHALL be: for `intake`, the candidates of the round (decided, left and held); for `stage`, the open items that the stage filter names; for `implement`, the Jobs created by the round plus 1 while a Job of the repository runs; for `open`, the candidate branches it may open; for `refine`, the items that the selection orders less the items in `selection.waiting` (keeping items after the round limit); for `alternatives`, the items that the check can take and has not checked.

#### Scenario: The stage selection counts the items that the filter names
- **WHEN** The store holds 4 open Ready items and the stage limit is 1.
- **THEN** The selection takes 1 item and its queue is 4.

#### Scenario: The refine selection counts the items that it orders
- **WHEN** The store holds 3 New items that refine can take and the limit is 1, or 3 ordered items where 1 enters `selection.waiting`.
- **THEN** The queue of the plan is 3 with 0 waiting (keeping items after the limit) and 2 when 1 waits.

#### Scenario: Implement cadence uses interval_minutes when idle and backlog_interval_minutes while a Job runs
- **WHEN** `_run_implement_adapter` runs with `SubmitResult(created=(), waiting=False)` or `SubmitResult(created=(), waiting=True)`.
- **THEN** It returns `queue=0` (using `interval_minutes`) when idle and `queue=1` (using `backlog_interval_minutes`) while a Job runs.
