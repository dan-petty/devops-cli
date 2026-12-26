# log-records Specification

## Purpose

The levels and the content of the log records of devops-cli: which level a fault, a degraded state and an event get, what a record names, and how often a failure logs.

## Requirements

### Requirement: Log levels follow a guide
A record SHALL be ERROR when the operation failed because of a fault of devops-cli or of its infrastructure that a person or an agent must act on. A record SHALL be WARNING for a degraded state that the program continues in, once when the state starts. A record SHALL be INFO for an event: a retry that the next attempt can fix, a failure that a command reported with its own exit code, a usage error and a result line. A retry SHALL log ERROR or WARNING only for its last failed attempt.

#### Scenario: A retry that the next attempt fixes
- **WHEN** an embedding request, a Qdrant call, a GitHub request or a `gh` call fails and the next attempt works
- **THEN** each retry gives one INFO record, and no record of the call has the level WARNING or ERROR

#### Scenario: A declined prompt
- **WHEN** a person declines `typer.confirm(..., abort=True)` in a command
- **THEN** the command exits with code 1 and prints `Aborted!`, `devops_cli.command_result` holds one INFO record with the `error.type` `Abort`, and no record holds a traceback

### Requirement: A failed renewal of the GitHub token warns once with its cause
When the renewal of an installation token fails and the kept token still serves, devops-cli SHALL log one WARNING for the run of failed renewals. The record SHALL hold the text of the error, or the reason of the lookup when no error came, and the error as `exc_info`. The next failed renewal SHALL log no record while the run lasts. A renewal that works SHALL end the run.

#### Scenario: Three renewals fail, then one works, then one fails
- **WHEN** the lookup of the token raises a `GitHubUnreadError` three times in a row after a first token, then returns a token, then raises the error once more
- **THEN** the log holds two WARNING records, and each holds the text of the error and the error as `exc_info`

#### Scenario: The lookup finds no token and gives a reason
- **WHEN** a renewal returns no token and the reason `the installation was removed`
- **THEN** the log holds one WARNING that holds the reason in parentheses

### Requirement: A failure logs one record at the layer that handles it
A function that raises an error SHALL NOT log the same failure before it raises. The raised error SHALL hold the name of the failed thing and the cause. A function that catches an error and goes on SHALL log it once, with its traceback, unless the error is a configuration fault whose message names the setting. A second fault that no handler of the raised error sees, such as a pod that stays after a failed probe, SHALL have its own record.

#### Scenario: A Qdrant operation fails
- **WHEN** a Qdrant upsert fails with a status that no retry covers
- **THEN** the call raises a `QdrantClientError` that names the collection, and the log holds no ERROR record of `ai/rag/qdrant.py`

#### Scenario: A probe fails and the pod cannot be deleted
- **WHEN** a probe raises an error and the delete of its pod fails
- **THEN** the probe raises its own error, and the log holds one ERROR record that names the pod and the reason of the delete

### Requirement: An error record keeps its traceback
A `logger.error` call in an `except` block SHALL pass `exc_info=True`, or SHALL be a `logger.exception` call. Ruff SHALL select `TRY400`, and a record of a configuration fault that drops the traceback SHALL carry `# noqa: TRY400` with its reason.

#### Scenario: A state file cannot be written
- **WHEN** a process with no `valkey-roadmap` cannot write its file of consecutive failures
- **THEN** the log holds one ERROR record whose `exc_info` is the `OSError` of the write

#### Scenario: The Ruff rule holds
- **WHEN** `uv run ruff check --select TRY400 src tests` runs
- **THEN** it reports no hit

### Requirement: A record names what failed
A record of a failure SHALL name the failed thing that is in scope, such as the repository, the collection, the file or the command, and the cause of the error.

#### Scenario: A repository read of the alternatives check fails
- **WHEN** the read of the repository `example/scanner` fails with `GitHub answered 502.`
- **THEN** the WARNING record holds `example/scanner` and `GitHub answered 502.`

#### Scenario: A dispatched command times out
- **WHEN** the MCP dispatcher stops a child process at its timeout
- **THEN** the WARNING record holds the command path and the timeout

### Requirement: The Job lines are JSON lines with a time and a level
`job_lines_to_stderr` SHALL write the round lines and the result line of a Job to stderr as one JSON object for each line, with `time`, `level`, `logger` and `message`, as the Service lines are.

#### Scenario: A result line of a Job
- **WHEN** a Job logs a result line inside `job_lines_to_stderr`
- **THEN** stderr holds one JSON line with the level `INFO`, a time, and a `message` that starts with `roadmap job result: job=stage`

### Requirement: A warning of the telemetry code reaches a reader
When the log bridge is on the root logger, a record of `devops_cli.telemetry` at WARNING or above SHALL reach stderr through `logging.lastResort`, unless another handler of the logger chain writes it.

#### Scenario: The bridge is the only handler of the root
- **WHEN** the export queue logs a warning on `devops_cli.telemetry.tracer` and the bridge is the only handler of the root logger
- **THEN** stderr holds the text of the warning once

#### Scenario: Another handler writes the record
- **WHEN** a handler other than the bridge is on the root logger
- **THEN** stderr gets no second copy of the warning

### Requirement: Job status, error, and fallback lines in job pods use JSON
`log_job_line` and `job_lines_to_stderr` SHALL write Job status lines, unhandled `fix-checks` and `fix-conflict` command errors, and `logging.lastResort` warnings to stderr as JSON lines with `time`, `level`, `logger`, and `message`.

#### Scenario: Telemetry fallback warning inside job_lines_to_stderr
- **WHEN** `devops_cli.telemetry` logs a warning via `logging.lastResort` inside `job_lines_to_stderr`
- **THEN** stderr receives one JSON object containing `time`, `level` equal to `WARNING`, `logger`, and the message

#### Scenario: Command error lines in fix-checks and fix-conflict
- **WHEN** `devops roadmap step fix-checks` or `fix-conflict` exits on an unhandled error
- **THEN** stderr receives one JSON object containing `time`, `level` equal to `ERROR`, and the error message

### Requirement: A Job pod writes the verified links of the reference step
In mode `plan`, `job_lines_to_stderr` SHALL write each verified link of the reference step to stderr as one JSON line. The line is `The reference step of #<n> verified <url> (<provider>, mode plan: not written) for the query: <query>.` on the logger `devops_cli.roadmap.references.links`. A documentation link has no query part. No other `INFO` record of the step SHALL reach stderr, because they hold the path of a file of another repository.

#### Scenario: The step verifies a permalink inside a Job pod
- **WHEN** the reference step runs in mode `plan` inside `job_lines_to_stderr` and verifies one permalink
- **THEN** stderr holds one JSON line with the level `INFO`, the logger `devops_cli.roadmap.references.links`, and a `message` that holds the URL of the permalink, `mode plan: not written` and the query that found the permalink

#### Scenario: A hit whose path the head commit does not hold
- **WHEN** the same run drops a hit because the head commit does not hold its path
- **THEN** stderr holds no line with that path

#### Scenario: The alternatives pod after the release
- **WHEN** an agent runs the query `{namespace="devops"} |= "The reference step of"` in Loki after an alternatives pod of the new release ended
- **THEN** the query returns the lines of that pod, one for each verified link that its result line counts in `references=`

### Requirement: A Job pod writes the decision records
`job_lines_to_stderr` SHALL write each decision record and each outcome record of a decision point to stderr as one JSON line, on the logger `devops_cli.roadmap.decision_point`. The `agent` phase of a `devops roadmap alternatives --job-item` run SHALL write its lines inside `job_lines_to_stderr`.

#### Scenario: The agent phase asks a decision point
- **WHEN** the `agent` phase of a `--job-item` run asks `alternatives.adr_conflict_asked` and the model answers
- **THEN** stderr holds one JSON line whose `message` starts with the word `decision` and holds the point, the item and the probability

### Requirement: An exported log record holds its span in the context
The log bridge SHALL give the trace id, the span id and the trace flags of a record to the OpenTelemetry `LogRecord` as a span in its `context`, and MUST NOT give them as arguments of their own. The exported record SHALL hold the same trace id and span id.

#### Scenario: A record with a trace id and a span id
- **WHEN** the log bridge exports a WARNING record that has a trace id and a span id
- **THEN** the span in the context of the OpenTelemetry record has the two ids and the sampled flag, and the exported record has the same two ids

#### Scenario: A command that fails with opentelemetry 1.46
- **WHEN** a `devops` command ends with an error, with opentelemetry-sdk 1.46.2 and an enabled log export
- **THEN** the command prints its message and no traceback, and the collector receives one log record of the command
