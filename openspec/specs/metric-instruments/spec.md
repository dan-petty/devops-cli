# metric-instruments Specification

## Purpose
The metrics that devops-cli sends over OTLP: each one is declared one time in `INSTRUMENTS` with its kind, and sent through `emit()`, so a dashboard can add up the values that many short-lived processes send.

## Requirements

### Requirement: Every metric is a declared instrument sent through emit
devops-cli SHALL send each OTLP metric through `emit()` with an instrument that `INSTRUMENTS` holds. No module other than `telemetry/instruments.py` SHALL call a metric method of the telemetry client (`increment_counter`, `record_gauge`, `record_histogram`). A call on `GLOBAL_METRICS`, the Prometheus registry that the Service serves on `/metrics`, sends no OTLP metric.

#### Scenario: The source tree keeps the rule
- **WHEN** a person runs `git grep -nE '\.(increment_counter|record_gauge|record_histogram)\(' -- src/devops_cli`
- **THEN** each line is in `src/devops_cli/telemetry/instruments.py`, or is a call on `GLOBAL_METRICS`

#### Scenario: A module writes a metric by name
- **WHEN** a module calls `get_tracer().record_gauge("devops_cli_example", 1.0)`
- **THEN** the `git grep` command of the scenario "The source tree keeps the rule" prints that call

#### Scenario: A module emits an undeclared instrument
- **WHEN** a module builds `Instrument("devops_cli_example_total", InstrumentKind.COUNTER, "1", "x")`, passes it to `emit()`, and a person runs `devops docs generate`
- **THEN** `docs/TELEMETRY.md` has no row for the metric, because its table lists the entries of `INSTRUMENTS` only

### Requirement: Embedding cache lookups count each text once
`devops_cli_embedding_cache_lookups_total` SHALL count each text that an embedding request looks up, one time, by `result`: `hit` or `miss`. A hit SHALL also carry `tier`: `memory` for the in-process cache, `valkey` for the Valkey cache, or `disk` for the disk cache. A request SHALL add a value only for a result that has texts. No other metric SHALL count embedding cache hits or misses.

#### Scenario: Three hits and two misses
- **WHEN** an embedding request gets five texts, three of which the in-process cache holds
- **THEN** `devops_cli_embedding_cache_lookups_total` gets the points `{result="hit", tier="memory"}` 3 and `{result="miss"}` 2, one time each

#### Scenario: A hit from Valkey
- **WHEN** an embedding request gets one text that only the Valkey cache holds
- **THEN** `devops_cli_embedding_cache_lookups_total` gets the one point `{result="hit", tier="valkey"}` 1

#### Scenario: A hit from the disk cache
- **WHEN** an embedding request gets two texts, one of which only the disk cache holds
- **THEN** `devops_cli_embedding_cache_lookups_total` gets the points `{result="hit", tier="disk"}` 1 and `{result="miss"}` 1, one time each

### Requirement: The devops-cli dashboard shows the embedding cache hit share
The devops-cli dashboard SHALL have the panel "Cache: share of embedding lookups that hit", which divides the embedding cache hits of each window by the lookups of the window, and shows 0 for a window with lookups and no hits. The window SHALL be `$__rate_interval` with a Min step of 15m.

#### Scenario: The panel query
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** its query is `(sum(increase(devops_cli_embedding_cache_lookups_total{job=~"$job",result="hit"}[$__rate_interval])) or sum(increase(devops_cli_embedding_cache_lookups_total{job=~"$job"}[$__rate_interval])) * 0) / sum(increase(devops_cli_embedding_cache_lookups_total{job=~"$job"}[$__rate_interval]))`
- **AND** its Min step is 15m

### Requirement: The tool-call instruments are declared and documented
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_tool_calls_total` and `devops_cli_roadmap_tool_limit_hits_total` as counters with the unit `1`, `devops_cli_roadmap_tool_answer_chars` as a histogram with the unit `{char}`, and `devops_cli_roadmap_tool_calls_per_run` as a histogram with the unit `{call}`. `docs/TELEMETRY.md` SHALL list each one with its kind and its unit.

#### Scenario: The registry and the document list the four instruments
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list the four names with the same kind and the same unit

### Requirement: No instrument attribute is named job or instance
The resource of a process sets the Prometheus labels `job` and `instance`, and a data point attribute with either name is lost. So no `emit()` call SHALL send an attribute named `job` or `instance`.

#### Scenario: The source tree keeps the rule
- **WHEN** a person runs `git grep -nE 'emit\(.*"(job|instance)"' -- src/devops_cli`
- **THEN** the command prints nothing

#### Scenario: A module sends the attribute job
- **WHEN** a module calls `emit(COMMAND_TOTAL, 1.0, {"job": "stage"})`
- **THEN** the `git grep` command of the scenario "The source tree keeps the rule" prints that call, and it does not print `emit(COMMAND_TOTAL, 1.0, {"row": "stage"})`

#### Scenario: A module sends the attribute job in a name or with a double star
- **WHEN** a module sets `labels = {"job": "stage"}` and calls `emit(COMMAND_TOTAL, 1.0, labels)` and `emit(COMMAND_TOTAL, 1.0, {**labels, "x": 1})`
- **THEN** the `git grep` command prints neither call, so the review of a change reads the labels that a variable holds

### Requirement: The devops-cli dashboard shows the tool calls of the planner
`k8s/devops/dashboards/devops-ai-rag.json` SHALL have the row "Planner Tools" with the panel "Planner Tool Calls and Answer Size". The panel SHALL chart the calls of each tool by outcome from `devops_cli_roadmap_tool_calls_total`, and the mean answer size of each tool from `devops_cli_roadmap_tool_answer_chars`. Each query SHALL select `job=~"$job"` and `row=~"$row"`.

#### Scenario: The dashboard JSON holds the tool panel
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/devops-ai-rag.json` runs
- **THEN** the "Planner Tool Calls and Answer Size" panel queries `devops_cli_roadmap_tool_calls_total` and `devops_cli_roadmap_tool_answer_chars` with `job=~"$job"` and `row=~"$row"`, and reports zero lint errors

#### Scenario: The panel reads each series through the function of its kind
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/devops-ai-rag.json` checks the panel
- **THEN** the counter is the first argument of `increase(`, and the histogram is the first argument of `increase(` inside `histogram_avg(`

### Requirement: The telemetry dashboard shows the alternatives check
The row "Alternatives check" of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL show the unchecked items, the oldest check age, the mean searches per check and the count of checks. A gauge SHALL give, for each `repo`, the value of the pod that sent the last sample in the time range, because each sweep pod that ended leaves its own series in the range. The histogram SHALL be read through `increase`.

#### Scenario: The queries of the three panels
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` checks the row
- **THEN** the lint reports no error, the gauge panels are "Unchecked: unchecked items by repository" and "Age: oldest check age by repository", and the histogram panels read `histogram_avg` and `histogram_count` of `sum by (verdict) (increase(devops_cli_roadmap_alternatives_searches{job=~"$job"}[$__range]))`

#### Scenario: Three sweep pods send the gauges in the range
- **WHEN** promtool evaluates the two gauge panels over 6 h, after three pods in turn sent 9, 6 and 4 unchecked items of one repository, and the first and the third sent the ages 9000 s and 300 s
- **THEN** the panels give 4 items and 300 s for that repository

### Requirement: The row seconds histogram is declared and documented
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_row_seconds` as a histogram with the unit `s` and the attributes `repo`, `row` and `result`. `docs/TELEMETRY.md` SHALL list it. One repository SHALL add at most one series for each pair of a row and a result, and the buckets SHALL add no series.

#### Scenario: The registry and the document list the histogram
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list `devops_cli_roadmap_row_seconds`, and the registry gives the kind histogram and the unit `s`

#### Scenario: The series of one repository are bounded
- **WHEN** one row of a repository runs in two rounds and ends with the same result
- **THEN** the histogram holds one series with the labels `repo`, `row` and `result`, and that series holds two samples

### Requirement: Each row that ran adds its seconds
A round of the roadmap SHALL send one sample of `devops_cli_roadmap_row_seconds` for each row that ran, with the seconds of its runner and the attributes `repo`, `row` and `result`. The `result` SHALL be `success`, `error`, `stopped` or `held`, with the same meaning as in `devops_cli_service_jobs_total`. A row that is not due, a row that the failure ledger suspends and a row that a clone failure keeps from running SHALL add no sample.

#### Scenario: Two rows run
- **WHEN** a round runs the rows `metrics` and `implement`, and the first takes 2.5 seconds and the second 7 seconds
- **THEN** the collector receives one sample of 2.5 seconds with `row` `metrics` and `result` `success`, and one of 7 seconds with `row` `implement` and `result` `success`, each with the attribute `repo`

#### Scenario: A row is not due or is suspended
- **WHEN** a round has a row that no trigger makes due, and a row that failed its limit of rounds on the same input
- **THEN** neither row adds a sample in that round

#### Scenario: A clone failure keeps a row from running
- **WHEN** the clone of the repository fails and the rows of the round need it
- **THEN** no runner is called and the histogram receives no sample

#### Scenario: A row raises
- **WHEN** a row takes 4 seconds and then raises an error
- **THEN** the collector receives a sample of 4 seconds with `result` `error`, and with `result` `stopped` when the error is the stop of the Service

### Requirement: The step seconds histogram is declared and documented
`INSTRUMENTS` SHALL hold the histogram `devops_cli_roadmap_step_seconds` (unit `s`, attributes `repo`, `row`, `step`, `result`). `docs/TELEMETRY.md` SHALL list it. One repository SHALL add at most 4 series to the histogram for the stage row (2 steps, 2 results). The buckets SHALL add none.

#### Scenario: The registry and the document list the instrument
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list `devops_cli_roadmap_step_seconds`, and the registry gives the kind histogram with the unit `s`

#### Scenario: The instrument text states the series count
- **WHEN** a test reads the description of the instrument
- **THEN** the histogram text holds "4 series"

### Requirement: Each step of a stage round adds its seconds
A stage round SHALL send one sample of `devops_cli_roadmap_step_seconds` for each call of a step, with the attributes `repo`, `row` `stage`, `step` and `result`. The `step` SHALL be `select` or `apply`. The `result` SHALL be `error` when the step raised an error, else `ok`. A replay of the golden set, which has no repository, sends none.

#### Scenario: A round selects and writes one item
- **WHEN** a round selects one item and the writer writes the item
- **THEN** the collector receives one sample for each of `select` and `apply` with `row` `stage` and `result` `ok`

#### Scenario: A write fails
- **WHEN** the writer fails to open the pull request of an item
- **THEN** the collector receives an `apply` sample with `result` `error`

### Requirement: The intake outcome counter is declared and documented
`INSTRUMENTS` SHALL hold the counter `devops_cli_roadmap_intake_candidates_total` (unit `1`, attributes `repo` and `result`). The `result` SHALL be `placed`, `duplicate`, `skipped` or `failed`. `docs/TELEMETRY.md` SHALL list the counter. One repository SHALL add 4 series, and the text of the instrument SHALL say "4 series".

#### Scenario: The registry and the document list the counter
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list `devops_cli_roadmap_intake_candidates_total`, the registry gives the kind counter with the unit `1`, and the text holds "4 series"

### Requirement: Each intake candidate counts once under its result
`apply_intake` SHALL take the keyword `repo` and SHALL add 1 to `devops_cli_roadmap_intake_candidates_total` for each candidate of the plan, with the attributes `repo` and `result`. A candidate that intake wrote with no possible duplicate SHALL count as `placed`, and one that it wrote with a possible duplicate SHALL count as `duplicate` and not as `placed`.

#### Scenario: Each outcome counts once
- **WHEN** a test runs `apply_intake` over four candidates that give the results `placed`, `duplicate`, `skipped` and `failed`
- **THEN** the counter holds 1 for each result, under the repository of the round

#### Scenario: A possible duplicate is placed
- **WHEN** the model names an Item as the possible original of a candidate
- **THEN** intake places the candidate, and the counter holds 1 for `duplicate` and 0 for `placed`

### Requirement: A candidate that is not written counts as skipped or failed
A candidate with the outcome skip, or whose Item a person changed since the plan, SHALL count as `skipped`. A candidate whose write raised `GitHubOperationError` SHALL count as `failed`. An error for a rate limit or a refused token SHALL go on, and the candidates that it keeps from running SHALL count nothing.

#### Scenario: An Item that a person changed
- **WHEN** a person changes the Item of a candidate between the plan and the write
- **THEN** the counter holds 1 for `skipped` and 0 for `failed`

#### Scenario: A rate limit
- **WHEN** the write of the second of three candidates raises a rate limit error
- **THEN** the error goes on, the counter holds 1 for `placed`, and the third candidate counts nothing

### Requirement: The intake round starts its four series at zero
The intake round SHALL add 0 to `devops_cli_roadmap_intake_candidates_total` for each of the four results of its repository before the first candidate, also when the round writes nothing.

#### Scenario: A round with no candidate
- **WHEN** the intake round runs over a repository with no candidate
- **THEN** the counter holds 0 for each of the four results

#### Scenario: A round with one candidate
- **WHEN** the intake round places one candidate
- **THEN** the counter holds 1 for `placed` and 0 for the other three results

### Requirement: The implement series are counted in the text of the instrument
One repository SHALL add 6 series for the implement row (3 steps, 2 results), and the buckets SHALL add none. The text of the instrument SHALL say "6 series", and `docs/TELEMETRY.md` SHALL hold it.

#### Scenario: The text states the series counts
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both hold "6 series" for the implement row and "10 series" for the stage row

### Requirement: An upstream status gauge holds one series for each service and component
`emit_service_status_telemetry` SHALL send `devops_cli_upstream_service_status` with the label `service` only, and `devops_cli_upstream_component_status` with the labels `service` and `component` only. The value holds the indicator or the component status, so a new status replaces the value of the one series.

#### Scenario: The indicator of a service changes
- **WHEN** GitHub reports the indicator `major` and then `none`
- **THEN** the export holds one series of `devops_cli_upstream_service_status` with `service=github`, and its last value is 0

#### Scenario: The status of a component changes
- **WHEN** the GitHub component `Actions` goes from `major_outage` to `operational`
- **THEN** the export holds one series of `devops_cli_upstream_component_status` for `Actions`, and its last value is 0

### Requirement: The decision point duration and failed instruments are declared and documented
`INSTRUMENTS` SHALL hold the histogram `devops_cli_decision_point_duration_seconds`, with the unit `s` and the attributes `point` and `resolver`, and the counter `devops_cli_decision_point_failed_total`, with the unit `1` and the attributes `point` and `error`. `docs/TELEMETRY.md` SHALL list both. The description of each instrument SHALL state its per-point bound: 3 series for the histogram and 7 for the counter.

#### Scenario: The registry and the document list both instruments
- **WHEN** A test reads `INSTRUMENTS` and the telemetry document
- **THEN** Both list `devops_cli_decision_point_duration_seconds` as a histogram with the unit `s` and `devops_cli_decision_point_failed_total` as a counter with the unit `1`

#### Scenario: The instrument texts state the series counts
- **WHEN** A test reads the description of each of the two instruments
- **THEN** The histogram text holds `3 series` and the counter text holds `7 series`

### Requirement: A cut tool answer names its cap
A stage planner tool that cuts its answer at a cap SHALL mark the answer with the name of that cap in the metadata of its `ToolReturn`: `lines` for `CONST_ROADMAP_REFINE_TOOL_MAX_LINES`, `chars` for the default character cap, `spec` for `CONST_ROADMAP_STAGE_SPEC_MAX_CHARS`, `log` for `CONST_ROADMAP_STAGE_LOG_MAX_COUNT`, and `map` for `CONST_ROADMAP_STAGE_MAP_MAX_FILES`. An answer that no cap cuts SHALL carry no cut name.

#### Scenario: A long answer names its cap
- **WHEN** a test calls a stage tool whose answer is longer than `CONST_ROADMAP_REFINE_TOOL_MAX_LINES` lines, and the same tool with a short answer
- **THEN** the long answer holds a cut name in its metadata and the short answer holds none

#### Scenario: A full history names the commit cap
- **WHEN** a test runs `git_log` on a history with one more commit than `CONST_ROADMAP_STAGE_LOG_MAX_COUNT`, and on a history that fits
- **THEN** the first answer names `log` and the second names no cap

#### Scenario: A full map names the file cap
- **WHEN** a test runs `repo_map` on a directory with more files than `CONST_ROADMAP_STAGE_MAP_MAX_FILES`, and on one that fits
- **THEN** the first answer names `map` and the second names no cap

### Requirement: The trace records the cap of a call
The record of a tool call in the run trace SHALL hold the cap that cut its answer, or None when no cap cut it.

#### Scenario: A trace keeps a cut answer
- **WHEN** a test absorbs messages that hold one cut tool answer and one whole tool answer
- **THEN** the first call record names the cap and the second names none

### Requirement: The cut counter is declared and documented
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_tool_cuts_total` as a counter with the unit `1`, and `docs/TELEMETRY.md` SHALL list it with its kind and unit. The end of a run SHALL add 1 to the counter for each cut answer with the labels tool, row, toolset and cap, and SHALL add nothing for an answer that no cap cut.

#### Scenario: One cut answer adds one count
- **WHEN** a test calls `end_run` with a trace that holds one cut call and one whole call
- **THEN** the counter receives one data point of value 1 with the labels of the cut call, and none for the whole call

#### Scenario: The registry and the document list the counter
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list `devops_cli_roadmap_tool_cuts_total` with the kind Counter and the unit 1

### Requirement: The inbox gauge is declared and documented
The instruments module SHALL declare `devops_cli_roadmap_inbox_items` as a gauge with unit `1` and list it in `INSTRUMENTS`. The description SHALL name the labels `repo` and `kind`. The telemetry document SHALL list the gauge with its kind and unit.

#### Scenario: The instrument list holds the inbox gauge
- **WHEN** The telemetry instruments are listed
- **THEN** The list holds `devops_cli_roadmap_inbox_items` with kind Gauge, unit `1` and a description naming `repo` and `kind`, and `uv run devops docs check` reports no error

### Requirement: The metrics row and inbox command send the count of each counted kind
`emit_inbox_counts` SHALL send one value of `devops_cli_roadmap_inbox_items` for each kind of `COUNTED_KINDS`, with the repository as the label `repo` and the kind as `kind`. The metrics row and `inbox_cmd` SHALL call it. The metrics row SHALL send no read that only an uncounted kind needs. It SHALL read `.github/labels.yml` from the clone of the rows when a fetch ended in it in the last 15 minutes, else from GitHub.

#### Scenario: Fake repository with known counts
- **WHEN** A fake repository returns two `blocked` lines and one `refine` line, and no line of the other counted kinds
- **THEN** The emitted points show 2 for `blocked`, 1 for `refine` and 0 for each other counted kind, with the repository name in `repo`

#### Scenario: A round with an updated clone
- **WHEN** a fetch ended in the clone 5 minutes before the round, and its default branch holds `.github/labels.yml`
- **THEN** the round sends no contents request, and the count of `labels` comes from the file of the clone

#### Scenario: A round with a clone that is not up to date
- **WHEN** the last fetch of the clone ended 16 minutes before the round, or failed, or the clone does not hold the file
- **THEN** the round reads `.github/labels.yml` from GitHub, and sends no request for `openspec/changes`

#### Scenario: The repository has no clone
- **WHEN** the folder of the clone does not exist
- **THEN** the round of that repository fails with the message that names the folder, as before, and sends no count

### Requirement: The inbox gauge holds one series for each counted kind of each repository
`devops_cli_roadmap_inbox_items` MUST hold one series for each counted kind of each repository. The counted kinds SHALL be `blocked`, `refine`, `split`, `alternatives`, `failed`, `stage_retry`, `claim`, and `labels`. Seven repositories SHALL give at most 56 series.

#### Scenario: One repository
- **WHEN** The inbox of one repository is sent
- **THEN** The gauge holds eight series, one for each counted kind

#### Scenario: Seven repositories
- **WHEN** The inbox of seven repositories holding a line of each counted kind is sent
- **THEN** The gauge holds at most 56 series, and each series has a `repo` label and a `kind` label

### Requirement: Person cause telemetry and alerts
The instruments module SHALL declare instruments for inflow, outflow, and age of typed person causes. An alert rule SHALL trigger when person cause daily inflow exceeds the daily cap.

#### Scenario: Person cause instruments declared
- **WHEN** Telemetry instruments are listed
- **THEN** The list holds counters for inflow and outflow and a gauge for age of typed person causes

### Requirement: The claims gauge is declared and documented
The telemetry module SHALL define `devops_cli_roadmap_claims` as a gauge with unit `1`.

#### Scenario: The gauge is registered
- **WHEN** a test imports `INSTRUMENTS` from `devops_cli.telemetry.instruments`
- **THEN** the tuple holds `devops_cli_roadmap_claims` with kind `GAUGE` and unit `1`, and the generated metric table of `docs/TELEMETRY.md` lists it

### Requirement: Each claimant kind gets a sample
A snapshot SHALL send one `devops_cli_roadmap_claims` sample for each claimant kind, with 0 for a kind that holds no open item.

#### Scenario: Each kind gets a sample
- **WHEN** one open item holds `owner/Service` and no item holds `owner/Agent` or `owner/Human`
- **THEN** the snapshot sends `claimant="service"` with 1, and `claimant="agent"` and `claimant="human"` with 0

### Requirement: One read of the store
The snapshot MUST read the items of the store once and send no extra GitHub request for the gauge.

#### Scenario: The request count is unchanged
- **WHEN** the metrics row collects a report that holds the gauge
- **THEN** the GitHub requests that the fake client recorded equal those of a report without the gauge

### Requirement: Label values
A series of the gauge MUST hold no issue number and no label named `owner`.

#### Scenario: The label sets are checked
- **WHEN** the snapshot sends the series of the gauge
- **THEN** each label name is `repo` or `claimant`, and no value is an issue number

### Requirement: A failed read sends nothing
A snapshot whose read of the items fails MUST send no sample of the gauge.

#### Scenario: The store raises
- **WHEN** the read of the label events raises `GitHubOperationError`
- **THEN** the snapshot sends no sample of the gauge, and the report holds an empty claim map

### Requirement: The implement job sends the seconds of its publish
The implement job SHALL send one sample of `devops_cli_roadmap_step_seconds` with the attributes `repo`, `row` `implement`, `step` `publish` and `result` for each publish of a branch: the push and the draft pull request. The `result` SHALL be `error` when the step raised an error, else `ok`. A stop SHALL send no sample.

#### Scenario: A run sends one sample
- **WHEN** a test runs the implement job over a Staged item and over a Planned item
- **THEN** the histogram holds one `publish` sample for each run with `row` `implement` and `result` `ok`

### Requirement: The item, branch and worktree values stay off the Service series
No series of the Service metrics SHALL carry a label named item, branch or worktree.

#### Scenario: The Service series of the metrics registry
- **WHEN** `uv run pytest -n 4 tests/telemetry/test_service_counter_series.py` runs.
- **THEN** The case `test_no_service_series_carries_an_item_branch_or_worktree_label` primes the Service counters, walks each sample of the metrics registry, and finds no label named item, branch or worktree on any of them.

### Requirement: Telemetry docs keep instance-id rule without stale Job list
`DocGenerator.generate_telemetry_docs()` SHALL state that pods which run at the same time need different `service.instance.id` values and name `OTEL_RESOURCE_ATTRIBUTES` in manifests under `k8s/devops/` as where each value is configured, and SHALL NOT contain `Both CronJob templates`, `cronjob`, or `devops-cli-job`.

#### Scenario: Rendered telemetry docs obey rule and drop stale list
- **WHEN** `DocGenerator.generate_telemetry_docs()` runs and `docs/TELEMETRY.md` is generated from it
- **THEN** the rendered text states the concurrency rule, names `OTEL_RESOURCE_ATTRIBUTES` and `k8s/devops/`, contains neither `Both CronJob templates`, `cronjob`, nor `devops-cli-job`, and passes `uv run devops docs check`

### Requirement: Brain task run counter starts at zero
`devops roadmap brain` SHALL create a zero child of `devops_cli_brain_task_runs_total` for each task and result pair that the code of its task records, before the first task runs.

#### Scenario: A daily run starts its run counter
- **WHEN** a test primes the brain task series for the `daily` command at a known time and reads the exporter
- **THEN** the exporter holds a `devops_cli_brain_task_runs_total` sample with the value 0 for each of the 30 pairs that the code records: `repair` with `ok`, `stopped`, `tempfail`, `off` and `planned`; `proposals` with `ok`, `tempfail`, `off` and `planned`; `consolidate`, `evaluate` and `review` with `ok`, `partial`, `tempfail`, `off` and `planned`; `daily` with `ok`, `partial`, `stopped`, `tempfail`, `off` and `planned`; and no sample for another pair

### Requirement: Brain task last success starts at the process start
`devops roadmap brain` SHALL set `devops_cli_brain_task_last_success_timestamp_seconds` to the process start time for each task that its command runs, before the first task runs. A task that ends with result `planned` SHALL set its last success sample to the run time.

#### Scenario: No task has succeeded
- **WHEN** a test primes the brain task series at a known time and reads the exporter
- **THEN** each `devops_cli_brain_task_last_success_timestamp_seconds` sample is within 5 seconds of that time and is not 0

#### Scenario: A plan run sets the last success sample
- **WHEN** a test calls `brain_upkeep.run_daily` with mode `plan` at a known time
- **THEN** each task of the run has a last success sample within 5 seconds of that time

#### Scenario: Valkey is not reachable at the start
- **WHEN** a test runs `devops roadmap brain daily` and the Valkey tiers do not open
- **THEN** the command exits 75, the exporter holds one `devops_cli_brain_task_runs_total` sample with the result `tempfail` and the value 1 for the task, and holds no `devops_cli_brain_task_last_success_timestamp_seconds` sample

#### Scenario: A task raises an error
- **WHEN** a test runs a brain task that raises an error after the Valkey tiers open
- **THEN** the error ends the command and the exporter holds one `devops_cli_brain_task_runs_total` sample with the result `tempfail` and the value 1 for the task

### Requirement: Person cause inflow counter starts at zero
The premise step in mode `on` and the watch row SHALL create a zero child of `devops_cli_roadmap_person_cause_inflow_total` for the repository and the cause that each can emit, before the first item.

#### Scenario: A premise round in mode on starts its inflow series
- **WHEN** a test runs a premise round in mode `on` for `example/app` and reads the exporter
- **THEN** the first `devops_cli_roadmap_person_cause_inflow_total` sample for `example/app` and `premise_reject` has the value 0

#### Scenario: A premise round in mode plan creates no series
- **WHEN** a test runs a premise round in mode `plan` for `example/app` and reads the exporter
- **THEN** the exporter holds no `devops_cli_roadmap_person_cause_inflow_total` sample for `example/app`

#### Scenario: A watch round starts its inflow series
- **WHEN** a test runs a watch round for `example/app` and reads the exporter
- **THEN** the first `devops_cli_roadmap_person_cause_inflow_total` sample for `example/app` and `watch_cycles` has the value 0

### Requirement: The last success gauge description names the process start time
The description of `devops_cli_brain_task_last_success_timestamp_seconds` in `INSTRUMENTS` SHALL say that the gauge holds the process start time until the first successful run of the task.

#### Scenario: The description is true
- **WHEN** a test reads the description of `BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS`
- **THEN** the text names the process start time and the first successful run

### Requirement: The parked items gauge is declared and documented

`INSTRUMENTS` SHALL hold `devops_cli_roadmap_parked_items` as a gauge with the unit `1`. Its description SHALL name the labels `repo` and `phase` and say that a parked item is one that neither the stage row nor the implement row takes. `docs/TELEMETRY.md` SHALL list the gauge with its kind and unit.

#### Scenario: The instrument list holds the parked gauge
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** it finds `devops_cli_roadmap_parked_items` as a gauge with the unit `1`, and the document lists it

### Requirement: The stalled items description names the parked item

The description of `devops_cli_roadmap_stalled_items` SHALL say that a Ready or Planned item that neither the stage row nor the implement row selects is parked and is not stalled. `docs/TELEMETRY.md` SHALL hold the same text.

#### Scenario: The stalled description names parked items
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both contain the word `parked`

### Requirement: The AI counter texts name their labels

The text of `devops_cli_ai_requests_total`, `devops_cli_ai_tokens_total` and `devops_cli_ai_spend_usd_total` SHALL name the label `request_type`, and the text of `devops_cli_ai_model_answers_total` SHALL name the label `served`.

#### Scenario: The instrument texts name the new labels

- **WHEN** a test reads the descriptions of the four AI instruments in `INSTRUMENTS`
- **THEN** the text of the three counters holds `request_type`, and the text of the answer counter holds `served`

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

### Requirement: The stalled items description names a throttle wait
The description of `devops_cli_roadmap_stalled_items` SHALL say that an item that waits behind the stage or implement limit is not stalled. `docs/TELEMETRY.md` SHALL hold the same text.

#### Scenario: The stalled description names the throttle wait
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both the instrument description and `docs/TELEMETRY.md` say that a throttle wait is not stalled

### Requirement: Brain proposal decisions counter
`devops_cli_brain_proposals_total` SHALL be a counter with an `outcome` attribute, declared in `INSTRUMENTS`, and SHALL count each proposal decision in mode `on` and each planned decision in mode `plan` under the outcomes `accepted`, `refused_no_source`, `refused_gate`, `refused_cap`, `planned_accept`, `planned_refuse` and `planned_refused_cap`.

#### Scenario: A plan run counts its planned decisions
- **WHEN** a test calls `brain_upkeep.run_daily` with mode `plan` over one sourced and one unsourced pending proposal and reads the exporter
- **THEN** `devops_cli_brain_proposals_total` holds outcome `planned_accept` with value 1 and outcome `planned_refuse` with value 1, and adds no `refused_cap` sample

#### Scenario: A cap refusal counts in on mode
- **WHEN** `accept_proposals` refuses a pending proposal at its cap in mode `on`
- **THEN** `devops_cli_brain_proposals_total` holds outcome `refused_cap` with value 1

### Requirement: Brain proposal counter starts at zero
`devops roadmap brain` SHALL create a zero child of `devops_cli_brain_proposals_total` for each outcome of `PROPOSAL_OUTCOMES` (`accepted`, `refused_no_source`, `refused_gate`, `refused_cap`, `planned_accept`, `planned_refuse` and `planned_refused_cap`) when it starts, before the first proposal decision, with the zero children of `devops_cli_brain_task_runs_total`. A zero sample SHALL NOT change a count.

#### Scenario: The outcome series exist before the first decision
- **WHEN** a test primes the brain task series for the `daily` or the `repair` command and reads the exporter
- **THEN** `devops_cli_brain_proposals_total` holds one sample with the value 0 for each of the 7 outcomes, and one of them matches the `outcome="refused_cap"` selector of the alert `BrainCapRefusals`

#### Scenario: A cap refusal adds to its primed series
- **WHEN** a test primes the brain task series and then counts one outcome `refused_cap`
- **THEN** the series of the outcome `refused_cap` holds the value 0 first and the value 1 after, with the same labels

### Requirement: The stalled items description names an open dependency
The description of `devops_cli_roadmap_stalled_items` SHALL say that an item with an open dependency is not stalled. `docs/TELEMETRY.md` SHALL hold the same text.

#### Scenario: The stalled description names an open dependency
- **WHEN** `uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py` runs
- **THEN** both the instrument description and `docs/TELEMETRY.md` say that an open dependency is not stalled

### Requirement: A complete sweep sends its time over OTLP
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_sweep_last_success_timestamp_seconds` as a gauge with the unit `s` and the attribute `repo`. A complete sweep of a repository SHALL send it with the Unix time of its end and the lower case repository name. A sweep that finds the lock of the repository held, or that has a failed row, SHALL send no value.

#### Scenario: A complete sweep
- **WHEN** `uv run pytest tests/telemetry/test_roadmap_sweep_gauges.py` runs a sweep of `Example/App` that completes
- **THEN** the collector receives one point of the gauge with `repo` `example/app`

#### Scenario: A row fails
- **WHEN** a row of the first of two repositories fails in `devops roadmap sweep`
- **THEN** the collector receives a point of the gauge for the second repository only

#### Scenario: The deadline ends a later repository
- **WHEN** a pod gets SIGTERM while it sweeps its second repository
- **THEN** the collector holds the success time of the first repository

### Requirement: The row pod counters are declared instruments

`INSTRUMENTS` SHALL declare the counters `devops_cli_service_jobs_total`, `devops_cli_service_stage_jobs_total`, `devops_cli_service_fix_checks_jobs_total` and `devops_cli_service_implement_jobs_total`, `_failures_total`, `_repair_rounds_total` and `_tokens_total` with unit `1`. The writer of each SHALL send it over OTLP and SHALL NOT write it to `GLOBAL_METRICS`.

#### Scenario: The stage counter

- **WHEN** the row `stage` counts the result `created` of a stage Job of `example/app`
- **THEN** the OTLP export holds `devops_cli_service_stage_jobs_total` at 1 with `repo="example/app"`, `result="created"` and `class="none"`, and `GLOBAL_METRICS` holds no series of that name

#### Scenario: The fix-checks counter

- **WHEN** the row `watch` counts an ended fix-checks Job of `example/app` with the result `planned`
- **THEN** the OTLP export holds `devops_cli_service_fix_checks_jobs_total` at 1 with `repo="example/app"` and `result="planned"`

#### Scenario: The four implement counters

- **WHEN** the row `implement` records an implement Job that failed with the class `plan_defect` after 1 repair round and 1,200 tokens
- **THEN** the OTLP export holds the Jobs counter at 1 with `repo`, `item_class`, `size_bucket` and `result="failed"`, the failures counter at 1 with `repo` and `class="plan_defect"`, and the repair rounds counter at 1 and the tokens counter at 1,200 with `repo` and `item_class`

### Requirement: The row pod gauges are declared instruments

`INSTRUMENTS` SHALL declare the gauges `devops_cli_service_job_suspended`, `devops_cli_service_job_retry_after_seconds`, `devops_cli_service_implement_consecutive_failures` and `devops_cli_service_webhook_delivery_failures` with unit `1`. The writer of each SHALL send it with `emit` and SHALL NOT write it to `GLOBAL_METRICS`.

#### Scenario: The two gauges of the ledger

- **WHEN** the ledger records that the row `implement` of `example/app` failed its limit of rounds with the class `provider` and waits 900 seconds
- **THEN** the OTLP export holds `devops_cli_service_job_suspended` at 1 and `devops_cli_service_job_retry_after_seconds` at 900, each with `repo`, `row` and `class`

#### Scenario: The count of consecutive failures

- **WHEN** the row `implement` records the third stop in a row of `example/app` with the class `plan_defect`
- **THEN** the OTLP export holds `devops_cli_service_implement_consecutive_failures` at 3 with that `repo` and `class`

#### Scenario: The failed deliveries of the metrics pod

- **WHEN** the metrics row of `example/app` finds 2 unresolved failed deliveries with the code 403
- **THEN** the OTLP export holds `devops_cli_service_webhook_delivery_failures` at 2 with `repo="example/app"` and `code="403"`

### Requirement: A pod sends a zero sample of the label set that it counts

In a cluster pod, the writer of a row pod counter SHALL send a zero sample of the label set that it is about to count with `prime_counter`, right before the count, so that `increase()` sees the first count. It SHALL send no zero sample of another label set. A process that runs on a workstation SHALL send the count only.

#### Scenario: The zero sample comes before the count

- **WHEN** a cluster pod runs the row `stage` of `example/app` and the row ends with `success`
- **THEN** the OTLP export gives a point of 0 and then a point of 1 of `devops_cli_service_jobs_total`, both with the same labels

#### Scenario: A label set that the pod does not count

- **WHEN** a cluster pod runs only the row `stage` of `example/app`, and the row ends with `success`
- **THEN** the OTLP export holds one series of `devops_cli_service_jobs_total`

#### Scenario: A workstation

- **WHEN** a process with no `KUBERNETES_SERVICE_HOST` counts the same row
- **THEN** the OTLP export gives no point of 0

#### Scenario: The first count of a new pod

- **WHEN** `promtool test rules` evaluates the counter of a sweep pod whose series starts with 0 and then has 1
- **THEN** `increase()` over 1 hour is above 0

### Requirement: A new row pod sends the reset of a gauge

A row pod SHALL send the reset of a gauge that an earlier pod set, with no memory of that pod. The failure ledger SHALL read the class of the old entry from `valkey-roadmap` before the entry changes or goes, and SHALL send 0 for that class.

#### Scenario: A suspended row succeeds in a later pod

- **WHEN** one `FailureLedger` suspends the row `refine` of `example/app` with the class `spend_limit`, and a second `FailureLedger` with empty memory records a success of that row in the same store
- **THEN** the second ledger sends 0 for `devops_cli_service_job_suspended` and `devops_cli_service_job_retry_after_seconds` with the class `spend_limit`

#### Scenario: A suspended row fails with another class in a later pod

- **WHEN** a second `FailureLedger` with empty memory records a failure of that row with the class `provider`
- **THEN** it sends 0 with the class `spend_limit`, and it sends the gauges of the class `provider`

### Requirement: A row pod module writes only a declared series

A test SHALL fail when a module below `src/devops_cli/roadmap/` or `src/devops_cli/github/` writes a series to `GLOBAL_METRICS` that `SERVICE_SERIES_NAMES` does not hold. The code of the Service process SHALL have a write of each name of `SERVICE_SERIES_NAMES`.

#### Scenario: A row pod module writes an undeclared series

- **WHEN** the guard of `tests/telemetry/test_row_pod_series.py` reads a sample module that writes a gauge which `SERVICE_SERIES_NAMES` does not hold
- **THEN** the guard gives a message with the file, the line and the name of the series

#### Scenario: The series that a row pod and the Service write

- **WHEN** the guard reads the writes of `shared_state.py` and `job_launcher.py`
- **THEN** it finds `devops_cli_service_budget_limit_requests`, `devops_cli_service_budget_spent_requests` and `devops_cli_service_job_create_refused`, and it gives no message for them

#### Scenario: The names of the Service

- **WHEN** a test reads `SERVICE_SERIES_NAMES`
- **THEN** it holds no row pod series, and the guard finds a write of each of its names in the code of the Service process

### Requirement: A scheduled run that the pause stops sends the time of the stop
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_run_last_paused_timestamp_seconds` as a gauge with the unit `s` and no attribute. A scheduled roadmap run that the maintenance pause stops SHALL send it with the Unix time of the stop. The sweep does not stop, so it SHALL NOT send it.

#### Scenario: A pause stops a scheduled run
- **WHEN** `devops roadmap split --skip-if-paused` runs while the maintenance pause is in force
- **THEN** the collector receives one point of the pause gauge

### Requirement: Brain review counter
`devops_cli_brain_review_total` SHALL be a counter with the attributes `class` and `verdict`, declared in `INSTRUMENTS`. It SHALL count each case that the brain review judged, with a pair of `REVIEW_VERDICTS`. `none` SHALL be a case with no verdict. `devops roadmap brain` SHALL create a zero child of each pair before the first task runs.

#### Scenario: A daily command starts the counter
- **WHEN** a test primes the brain task series for the `daily` command and reads the exporter
- **THEN** the exporter holds a `devops_cli_brain_review_total` sample with the value 0 for each of the 16 pairs, and no sample for another pair

#### Scenario: The pairs of the counter
- **WHEN** a person reads `REVIEW_VERDICTS`
- **THEN** it holds `topic` with `add`, `refuse` and `none`, `approval` with `approve`, `publish`, `refuse` and `none`, `conflict` with `stale` and `none`, `due` with `confirm`, `stale` and `none`, and `pair` with `distinct`, `conflict`, `supersede` and `none`

### Requirement: The conflict gauge description names the active-peer rule
The description of `devops_cli_brain_conflicts_open` in `INSTRUMENTS` SHALL state that the gauge counts active brain entries that have at least one active entry in `conflict_with`, by kind. `docs/TELEMETRY.md` SHALL hold the generated description.

#### Scenario: The instrument text states the rule
- **WHEN** An offline test in `tests/telemetry/test_telemetry_instruments.py` reads the description of `BRAIN_CONFLICTS_OPEN`.
- **THEN** The description states that an entry counts only when `conflict_with` names an active entry.

#### Scenario: The telemetry reference matches the instrument
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs.
- **THEN** The hook exits 0 and `docs/TELEMETRY.md` holds the generated description with the active-peer rule.

### Requirement: The alternatives coverage instruments are declared and documented
`INSTRUMENTS` SHALL hold the gauge `devops_cli_roadmap_alternatives_unchecked_items` (unit `1`), the gauge `devops_cli_roadmap_alternatives_oldest_check_age_seconds` (unit `s`) and the histogram `devops_cli_roadmap_alternatives_searches` (unit `1`). The alternatives job SHALL send them through `emit()`. `docs/TELEMETRY.md` SHALL list each one with its kind and its unit.

#### Scenario: The registry and the document list the three instruments
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list the three names with the kinds gauge, gauge and histogram, and the units `1`, `s` and `1`
