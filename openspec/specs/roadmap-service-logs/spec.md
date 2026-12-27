# roadmap-service-logs Specification

## Purpose
Provides unified failure logging and error reporting for roadmap service jobs, retains git clone failures, and suppresses noisy tracebacks for configuration errors.

## Requirements

### Requirement: Configuration error handling in roadmap service
When a managed repository listed in `service.repos` lacks `.github/roadmap.toml`, `service_job` SHALL raise a `ConfigurationError` specifying the missing path and advising to commit the configuration or remove the repository.

#### Scenario: Missing roadmap configuration in service
- **WHEN** `service_job` executes for a repository lacking `.github/roadmap.toml`
- **THEN** it raises a `ConfigurationError` with `key="service.repos"` and `details={"path": ".github/roadmap.toml"}`

### Requirement: Unified job failure reporting with clone error retention
When roadmap jobs fail during execution, `run_due_jobs` SHALL raise a `RoadmapRunError` naming each failed job alongside the first line of its error, preserving clone errors and attaching an `ExceptionGroup` containing all member failures annotated with their job names.

#### Scenario: Multiple jobs fail including clone failure
- **WHEN** jobs fail due to a clone error and a job runner error
- **THEN** `RoadmapRunError` message names each job and error line capped at 256 characters, and `__cause__` is an `ExceptionGroup` containing each exception

### Requirement: Configuration-only failure traceback suppression in service logging
When a service job execution fails exclusively due to configuration errors, the service worker SHALL log a single ERROR record without `exc_info` containing the repository and error message. For any unexpected error, the worker SHALL log an ERROR record with full `exc_info`.

#### Scenario: Service logs configuration-only failure
- **WHEN** a service job execution raises a `ConfigurationError` or a `RoadmapRunError` containing only `ConfigurationError`s
- **THEN** the service logs one ERROR record without a traceback, recording `repo` and `result="error"`

#### Scenario: Service logs unexpected failure
- **WHEN** a service job execution raises an unexpected error or a mixed error group
- **THEN** the service logs an ERROR record with `exc_info=True` showing the exception traceback

### Requirement: CLI literal error printing on failed roadmap run
When `devops roadmap run --confirm` encounters a `RoadmapRunError`, it SHALL print the exception message literally using safe markup printing without tracebacks and exit with code 1.

#### Scenario: CLI run failure output
- **WHEN** `devops roadmap run --confirm` fails with a `RoadmapRunError`
- **THEN** the command prints the error message safely without evaluating Rich markup and exits with code 1

### Requirement: Service JSON log lines carry the ids of the open span
Each JSON line that the roadmap Service writes to stdout while a span is open SHALL carry the `trace_id` and `span_id` of that span: a span of the own tracer, else the current OpenTelemetry span. A line written with no open span SHALL carry neither key.

#### Scenario: A line written in a span of the own tracer
- **WHEN** a Service logger writes a record while a span of the own tracer is open
- **THEN** the JSON line carries the `trace_id` and `span_id` of the exported span

#### Scenario: A line written in an OpenTelemetry span
- **WHEN** a Service logger writes a record while only an OpenTelemetry SDK span is open
- **THEN** the JSON line carries that span's trace id as 32 hex characters and its span id as 16 hex characters

#### Scenario: A line written with no open span
- **WHEN** a Service logger writes a record with no open span
- **THEN** the JSON line has no `trace_id` key and no `span_id` key

### Requirement: The error line of a round names every failed item
The error line of a failed round SHALL keep the first 256 characters of the first line of each error, and then give the number of each failed item of an error that has failed items.

#### Scenario: A long reason of the first item
- **WHEN** the stage row fails three items and the first line of its error is longer than 256 characters
- **THEN** the error of the round ends with `(failed items: #1, #2, #3)`

### Requirement: Each roadmap job logs one result line for each attempt
The stage, implement, refine, refine judge, alternatives, intake, fix-checks, retitle, and review jobs SHALL log one `roadmap job result` line for each attempt, including `pipeline=<PIPELINE_VERSION>` and `unit=<unit|->` before `version=<__version__>`. A line SHALL hold numbers and fixed names only, never issue or model text.

#### Scenario: A stage round of three tried items
- **WHEN** a stage round stages one item, stops one on its budget, fails one and leaves one out
- **THEN** three lines give `staged success=true first_pass=true`, `needs_split success=false first_pass=false` and `failed class=plan_defect first_pass=false`

#### Scenario: A killed implement Job
- **WHEN** the implement row reports a Job that the kernel killed for its memory after 1200 seconds
- **THEN** one line gives `result=stopped success=false class=oom infra=true seconds=1200`

#### Scenario: Issue text in a value
- **WHEN** a result or a name holds a space
- **THEN** the line holds `other` in its place

#### Scenario: An attempt context tracking efficiency metrics
- **WHEN** an attempt runs inside an attempt context with model calls, tokens, seconds, cost in micro-dollars and GitHub requests
- **THEN** the result line holds `model_calls`, `tokens`, `seconds`, `cost_usd_micros` and `gh_requests`

#### Scenario: Pipeline version and unit name
- **WHEN** `log_job_result` runs with `unit="stage-123"` or no `unit` across two `__version__` values
- **THEN** every line holds unchanged `pipeline` equal to `PIPELINE_VERSION` and `unit=stage-123` or `unit=-`

### Requirement: An intake candidate that another writer changed logs no result line
When the write of an intake candidate raises `RoadmapItemChangedError`, intake SHALL log no `roadmap job result` line for that candidate, and SHALL still add 1 to `devops_cli_roadmap_intake_candidates_total` with `result=skipped`. The other candidates of the round SHALL each log their line.

#### Scenario: Another writer placed one of three candidates
- **WHEN** the write of candidate 2 of 3 raises `RoadmapItemChangedError` and the other two are placed
- **THEN** intake logs two result lines, `placed` for candidates 1 and 3, and no line for candidate 2

### Requirement: The stage line counts the plan calls of the attempt
The `plan_calls` count of a `stage` result line SHALL be the number of plan calls that the attempt made to the model, also when the client keeps no run trace. An attempt that starts from a kept plan SHALL log its line with no `plan_calls` field, and SHALL NOT write 0.

#### Scenario: A client with no trace
- **WHEN** a plain client with no run trace makes one plan call and the item is staged
- **THEN** the line holds `result=staged` and `plan_calls=1`

#### Scenario: A kept plan
- **WHEN** an earlier attempt kept the plan of an item and the next attempt stages that plan with no plan call
- **THEN** the line holds `result=staged` and no `plan_calls` field

#### Scenario: A new plan after a refused kept plan
- **WHEN** the checks refuse the kept plan of an item, and the attempt stages a new plan from one plan call
- **THEN** the counts of the attempt hold no `plan_calls`, so its line holds no `plan_calls` field

### Requirement: Roadmap job result lines export through the OpenTelemetry logging bridge
The `devops_cli.roadmap.job_result` logger SHALL log at INFO level. The OpenTelemetry logging handler SHALL export records from `devops_cli.roadmap.job_result` at INFO level, while keeping WARNING level as the minimum for records from other loggers.

#### Scenario: Job result line exported when root logger is at WARNING
- **WHEN** the root logger is configured at WARNING level and a roadmap job result line is logged
- **THEN** the OpenTelemetry logging handler receives the record and exports it to OTLP

#### Scenario: Other INFO log records are not exported
- **WHEN** a logger other than `devops_cli.roadmap.job_result` logs a record at INFO level while the handler is at WARNING level
- **THEN** the record is not exported to OTLP

### Requirement: A Service log line names the repository of its work
Each JSON line and each exported log record that the roadmap Service writes while a repository reference is current SHALL carry `repo` with the casefolded `owner/name` of that reference. The router's delivery line, and the work of a sweep or of a metrics run on one repository, SHALL have a current reference. `RepoContextFilter` SHALL leave a record unchanged when no reference is current.

#### Scenario: A router delivery record names its repository
- **WHEN** the router handles a signed delivery for `Example-Org/Repo1` and writes its one record through `_Delivery.conclude` in `src/devops_cli/server/routes/webhooks.py` inside the scope of that repository
- **THEN** the JSON line holds `repo` with the value `example-org/repo1`

#### Scenario: A sweep names its repository
- **WHEN** a row of `devops roadmap sweep` for `Example-Org/App` writes one line and fails
- **THEN** the JSON line of the row and the exported record of the failure hold `repo` with the value `example-org/app`

#### Scenario: A metrics run names its repository
- **WHEN** `devops roadmap metrics` fails for `Example-Org/App`
- **THEN** the exported record of the failure holds `repo` with the value `example-org/app`

#### Scenario: A record with no current repository
- **WHEN** a Service logger writes a record that carries no `repo` of its own, with no current reference, through `RepoContextFilter` of `src/devops_cli/telemetry/repo_context.py`
- **THEN** the JSON line has no `repo` key

### Requirement: A failed implement Job with no result logs the class of its end
The implement report SHALL give a Job that has the condition Failed and left no `implement.result` the failure class of its pod end and its log on the result line, also when it stops nothing because the item is closed, claimed, or in a Status that is no stop. It SHALL write no stop and no comment for such an item. A stop on record SHALL keep its class.

#### Scenario: A killed Job of an item that closed during the run
- **WHEN** the pull request of an item merged during the run, the container `agent` of its Job ended with exit status 137 and the reason `OOMKilled`, and the Job left no result
- **THEN** the result line holds `result=stopped`, `class=oom` and `infra=true`, and the record of the item holds no `implement.stopped`

### Requirement: The implement line holds the counts of its own Job only
The write that records a new Job on its item SHALL clear `implement.tools`, `implement.brain` and `implement.repair_rounds`. The implement result line SHALL then hold `repair_rounds`, `tool_calls`, `tool_errors`, `tool_error_top`, `tool_error_class` and the `brain_*` fields only from the record that the runner of that Job wrote.

#### Scenario: A Job that left no result after an earlier Job
- **WHEN** the record of an item holds the tool counts and 2 repair rounds of an earlier Job, and the next Job of the item fails with no result
- **THEN** the result line of that Job holds `repair_rounds=0` and no `tool_calls`, `tool_errors`, `tool_error_top`, `tool_error_class` or `brain_*` field

#### Scenario: A Job that ended at the draft
- **WHEN** the runner of a Job recorded the result `drafted` with 37 tool calls and 2 tool errors
- **THEN** the result line holds `tool_calls=37` and `tool_errors=2`

### Requirement: The refine line names each failed check of a job failure
A refine attempt whose job failed SHALL write each failed check as a name `failed_<n>` of its result line: each failed part of a form check first, then the value of each other check of `JobCheck`. A line whose failure holds no form check SHALL keep `class=none`.

#### Scenario: A check that is no form check
- **WHEN** a refine round fails with the check `missing_source`, `unanswered_question`, `investigation_stopped` or `judge_refused`
- **THEN** the result line holds `class=none` and the name of the check in a name `failed_<n>`, such as `failed_1=missing_source`

#### Scenario: A form check beside another check
- **WHEN** a refine round fails with an empty `then` of the first criterion and a fact that no source answers
- **THEN** the result line holds `class=form_check`, `failed_1=acceptance_criteria.0.then` and `failed_2=missing_source`

### Requirement: A dry run of a fix Job logs no result line
The watch row SHALL write no `roadmap job result:` line for a fix-checks or fix-conflict Job that ended with the result `planned`, and SHALL still write the outcome in the Job annotation `roadmap.devops-cli/outcome`.

#### Scenario: A fix-conflict Job of mode plan
- **WHEN** a fix-conflict Job of mode `plan` ends with the result line `planned`
- **THEN** the round reports the outcome `planned`, writes the annotation, and writes no `roadmap job result:` line

#### Scenario: A fix-conflict Job with another result
- **WHEN** a fix-conflict Job ends with the result line `stopped`
- **THEN** the round writes one result line with `job=fix_conflict` and `result=stopped`

### Requirement: Each failed item logs one line with counts
The roadmap jobs SHALL log one line with counts and no model text for each failed stage item with its step and class, and for each ended implement Job with its state, class, repair rounds, tokens and runner digest. Each line SHALL name the repository before the item, and SHALL end with the devops-cli version.

#### Scenario: A failed item
- **WHEN** a stage round fails an item whose plan publish refused
- **THEN** one `stage item failed` line gives the repository, the item, the step `plan` and the class `plan_defect`

#### Scenario: An implement attempt
- **WHEN** the implement row reports a Job that failed with an out-of-memory log on runner digest `sha256:<a>`
- **THEN** one `implement attempt` line gives the repository, the item, `state=failed class=oom` and that digest

### Requirement: No job comment repeats a content line of the issue body
The store fake `InMemoryRoadmapStore.job_comment` SHALL fail a test when a job comment holds a content line of the body of its issue. A blank line, a hidden marker, an HTML tag, a heading, a table rule and a fence are no content line. A person comment and an old comment SHALL not be judged.

#### Scenario: A comment that holds a line of the body
- **WHEN** a test posts a job comment that holds a content line of the body of its target issue
- **THEN** the store fake fails the test and names the line

#### Scenario: A comment that holds structure only
- **WHEN** a test posts a job comment that holds a heading, a table rule, a marker and an HTML tag that the body holds too
- **THEN** the post succeeds

### Requirement: The result line of a Job attempt names the Job in unit
The `roadmap job result` line of an attempt that a Job pod ran SHALL hold `unit=<Job name>` for the implement, fix-checks, fix-conflict and stage jobs, also when the Service writes the line for a Job that left none. The line of a job that runs only in the Service process SHALL hold `unit=-`.

#### Scenario: An implement, fix-checks or fix-conflict Job is reported
- **WHEN** `uv run pytest tests/roadmap/implement/test_roadmap_implement_submit.py tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py` runs the report of an ended Job
- **THEN** the result line holds `unit=` with the name of the Job

#### Scenario: A stage Job ends
- **WHEN** a stage Job logs the lines of its attempt, ends on its deadline, or fails with no check-in that the Service reads
- **THEN** each line holds `unit=` with the name of the stage Job

#### Scenario: A Service-only job
- **WHEN** refine writes a result line
- **THEN** the line holds `unit=-`

### Requirement: The stage line holds the model calls of the agent run
The `stage` result line of an attempt that a stage Job ran SHALL hold `model_calls` with the count of model requests of the agent run, and `plan_calls=1`. A line of an attempt with no such count SHALL hold no `model_calls` field.

#### Scenario: An agent run with many requests
- **WHEN** `uv run pytest tests/roadmap/stage/test_roadmap_stage_publish.py` publishes an agent run with 154 requests
- **THEN** the line holds `result=staged`, `first_pass=true`, `plan_calls=1` and `model_calls=154`

#### Scenario: An outcome file that publish refuses
- **WHEN** `publish` refuses the outcome file of the agent
- **THEN** the line holds no `model_calls` field

### Requirement: The stage and implement lines hold the model and cost of the agent run
The `stage` and `implement` result lines of an attempt whose agent run the spend ledger counted SHALL hold `cost_usd_micros`, `models`, `input_tokens_p50`, `input_tokens_max`, `model` and `route`, with the names and the units of the lines of refine. The `implement` line SHALL hold `cost_usd_micros` from the tool marks that its runner recorded. A line of an attempt with no counted model request SHALL hold none of these fields, and SHALL hold no `cost_usd_micros=0` in their place.

#### Scenario: A stage agent run that the ledger counted
- **WHEN** `uv run pytest tests/roadmap/stage/test_roadmap_stage_publish.py` publishes an outcome with `cost_usd_micros=4200`, `models=1`, the input token counts, `model` and `route`
- **THEN** the line holds each of those fields with the same value

#### Scenario: A stage outcome with no usage
- **WHEN** `publish` reads an outcome that holds none of those fields
- **THEN** the line holds none of those fields

#### Scenario: An implement runner that recorded the cost
- **WHEN** the tool marks of the runner of an implement Job hold `cost_usd_micros=4200`
- **THEN** the line holds `cost_usd_micros=4200` next to `model`, `route`, `models`, `input_tokens_p50` and `input_tokens_max`

### Requirement: A pod command writes each result line to stderr one time
A `devops roadmap` command that a pod runs SHALL write each result line that it logs to its stderr one time, because the job grades read only the container logs. This SHALL include the lines of the rows that `devops roadmap sweep` runs in its own process, and the lines of `devops roadmap brain daily`.

#### Scenario: A sweep row reports a result
- **WHEN** `devops roadmap sweep --skip-if-paused` runs a row in its own process and the row logs a result line
- **THEN** the stderr of the command holds that result line one time as a JSON line

#### Scenario: The daily brain run reports a result
- **WHEN** `devops roadmap brain daily` runs for two repositories
- **THEN** the stderr of the command holds one `brain_daily` result line for each repository

#### Scenario: A test runs a command that writes no line to stderr
- **WHEN** a test runs a command through the shared `cli` fixture with `--job-item`, `--phase` or `--skip-if-paused`, and the command logs a result line that is not on its stderr one time
- **THEN** the fixture fails the test

### Requirement: A line that a document names leaves the pod of a sweep
A row of `devops roadmap sweep` SHALL write these lines with `log_job_line`, so that stderr and the exported records hold them with their repository: the reason why the alternatives check is off, each branch that the row `open` would open in the mode `plan`, and each implement Job that left its item out. A round SHALL write each of these lines one time for its repository, branch or Job. The minimum level of the other loggers SHALL stay `WARNING`.

#### Scenario: The alternatives check of a private repository is off
- **WHEN** `devops roadmap sweep` runs the row `alternatives` for a private repository, and runs again before the row is due
- **THEN** stderr and the exported records hold one line that starts with `The alternatives check of example-org/app is off:`, with the reason and with `repo` equal to `example-org/app`

#### Scenario: The row open runs in the mode plan
- **WHEN** a round of the row `open` in the mode `plan` finds one pushed branch with no pull request
- **THEN** stderr holds one JSON line with the item, the branch and the head, and the round sends no write to GitHub

#### Scenario: An implement Job left its item out
- **WHEN** the implement round reports a Job whose result is `skipped`
- **THEN** stderr holds one JSON line with the Job, the item and the count of such Jobs in a row

#### Scenario: The alert row leads to the reason
- **WHEN** a live check runs the query of the row `RoadmapServiceAlternativesNotSearching` of `docs/CLUSTER.md` in the Loki of the cluster for a repository with the check off
- **THEN** it finds the line with the reason for each round of the row in the time range
