# roadmap-alert-investigation Specification

## Purpose

The task job looks for the cause of an alert issue before refine plans it. This capability says which issue gets a run, what the run may read, how code checks its evidence, and what it writes.

## Requirements

### Requirement: An alert issue gets one investigation for each episode
The row `task` SHALL submit an open, New issue of the incident step that nobody claims and that has no result for its current episode, before any task item. It SHALL submit none when `roadmap.task.alerts.mode` is `off` or when the runs of the last 24 hours reach `roadmap.task.alerts.max_runs_per_day`.

#### Scenario: A new alert issue
- **WHEN** the incident step opened an issue and a task item is due too
- **THEN** the row submits the alert issue first

#### Scenario: The same episode
- **WHEN** a run gave a result and the incident step comments the start of the same episode
- **THEN** the issue is not due

#### Scenario: The alert starts again
- **WHEN** the newest comment of the incident step names a start after the issue opened and after the last run
- **THEN** the issue is due again

#### Scenario: The runs of the day are used up
- **WHEN** the runs of the last 24 hours on open and closed issues reach the limit
- **THEN** no alert issue is due

### Requirement: An investigation runs for a private repository only
The step SHALL read the visibility of the repository from GitHub before the run and again before the comment. It SHALL start no run and write no comment when the repository is public or the read fails.

#### Scenario: The visibility is not known
- **WHEN** the read of the visibility fails
- **THEN** the step ends with the result `not_private`, calls no model and writes nothing

#### Scenario: The repository becomes public during the run
- **WHEN** the repository is public at the end of the run
- **THEN** the step writes no comment

### Requirement: The run has read tools only
The run SHALL offer the repository tools, the GitHub read tools and the tools `query_metrics`, `read_logs` and `list_alerts`. It SHALL offer no web search, no page fetch, no shell and no write tool. Each live read SHALL take its address from the settings, cover at most 48 hours, 20 series or 200 log lines, hold at most `roadmap.task.read_max_chars` characters plus notices, and mask secrets before the cut.

#### Scenario: The tools of a request
- **WHEN** the run sends a model request
- **THEN** the offered tools are the read tools of this requirement and no other tool

#### Scenario: A log line with a secret
- **WHEN** a log line holds a GitHub token
- **THEN** the answer of `read_logs` does not hold the token

#### Scenario: A log line with an instruction
- **WHEN** the model repeats a log line that asks to close the issue and mentions an account
- **THEN** the step writes one comment with no mention and no tag, and changes no label and no state

### Requirement: The run reads the error of a failed row
The prompt of the run SHALL name the Loki query of the error that `keep_going` writes for a failed row of `roadmap-sweep` or `roadmap-metrics`, because the pod log does not hold it. It SHALL say that the failure class `ci_infra` is the default for an unknown error. It SHALL allow the next step `no_change` for a failed row only when the cause quotes the text of the error.

#### Scenario: The query finds the message
- **WHEN** the messages `run_part_failed` and `run_part_ended_run` are written for a row of a repository
- **THEN** the pattern of the query in the prompt matches each of them

### Requirement: Code checks the evidence before the comment
Code SHALL run each cited query again on the same time window. It SHALL mark a query that fails or gives no data, and SHALL change the next step `fix` to `unknown` when no cited query holds.

#### Scenario: No query holds
- **WHEN** the reply has the next step `fix` and each cited query gives no data in the second run
- **THEN** the comment has the next step `unknown` and marks each query `no data`

### Requirement: The result is one comment
In the mode `on`, the step SHALL write one comment for each episode with the cause, the next step, the evidence, the sources, what was not checked, the new tokens and the cost. With the next step `person`, a free issue SHALL get the owner `Human`. The step SHALL close no issue. In the mode `shadow`, the step SHALL write the text to its result line and no comment. A run that reaches `roadmap.task.alerts.token_budget` or `roadmap.task.alerts.time_limit_minutes` SHALL write the reason and no cause.

#### Scenario: A person must act
- **WHEN** the reply has the next step `person` and nobody owns the issue
- **THEN** the issue gets the owner `Human` and stays open

#### Scenario: The mode shadow
- **WHEN** a run ends in the mode `shadow`
- **THEN** its result line holds the text of the comment, the issue has no new comment, and the episode is not due again

#### Scenario: A limit ends the run
- **WHEN** the run reaches its token budget
- **THEN** the comment gives the reason of the stop, and the same episode starts no second run

### Requirement: Refine waits for the first result
In the mode `on`, refine SHALL leave an alert issue of a private repository until its first result, for at most 6 hours after the issue opened. The proposal request SHALL hold the newest investigation comment as `alert_investigation`, or null.

#### Scenario: No result yet
- **WHEN** an alert issue opened one hour ago and has no result
- **THEN** a refine round names the wait and makes no model call for the issue

#### Scenario: No result after 6 hours
- **WHEN** an alert issue opened 6 hours ago and has no result
- **THEN** refine does not wait for it
