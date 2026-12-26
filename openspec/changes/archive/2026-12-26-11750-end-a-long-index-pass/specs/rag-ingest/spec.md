## ADDED Requirements

### Requirement: A pass ends before the deadline of its pod
`devops ai rag ingest` SHALL work for 90 % of the time until `ARGO_DEADLINE` and SHALL start no new batch after that. With no `ARGO_DEADLINE`, or with its zero time, the pass SHALL have no end. A repository that is not finished SHALL keep its stored files and get no recorded head. Each later repository SHALL still get its visibility and the check of its head. The command SHALL exit 0 when no repository failed.

#### Scenario: A pass runs out of time in the first repository
- **WHEN** the time ends after the first of three files of `owner/long`, `owner/same` did not change, and `owner/new` has a new head
- **THEN** the store holds one file of `owner/long`, no head is recorded for it, `owner/same` is a success, no file of `owner/new` is read, and the next pass embeds the files that are left

#### Scenario: A batch failed before the stop
- **WHEN** a batch of a repository failed and the time then ends
- **THEN** the pass of that repository fails with an error that names the file

#### Scenario: A retry has less time
- **WHEN** Argo starts a pod whose `ARGO_DEADLINE` is 8 minutes away
- **THEN** the pass starts no new batch after 7 minutes and 12 seconds

## MODIFIED Requirements

### Requirement: Run span and metric
Each repository's run SHALL be one `trace_span` and MUST count `devops_cli_rag_ingest_runs_total{repo,result}` in `GLOBAL_METRICS`. `result` SHALL be `success`, `error`, or `deadline` for a repository that waits for the next pass. A `deadline` run SHALL NOT set `devops_cli_rag_ingest_last_success_timestamp_seconds`, and SHALL log one warning with the repository and the count of files that are left.

#### Scenario: Metric labels
- **WHEN** A pass indexes one repository successfully and fails another
- **THEN** Two spans exist and `devops_cli_rag_ingest_runs_total` has `repo` and `result` labels with `success` and `error`

#### Scenario: A repository that waits for the next pass
- **WHEN** a pass stops in a repository with two files left
- **THEN** the counter has a sample with `result="deadline"` for it, and the warning names the repository and the count 2

### Requirement: The lag alert fires 30 minutes after the last success
The `RagIngestBehind` rule SHALL read `devops_cli_rag_ingest_last_success_timestamp_seconds` with a lookback of one day for each repository, and of one hour for the alert with no `repo` label. A repository whose last success is older than 1,800 seconds SHALL fire with its `repo` label, also when Prometheus holds no sample in the last 5 minutes. A pass takes one repository after the other, and the files of a merge take 3 to 10 minutes, so the rule SHALL NOT fire at a shorter gap.

#### Scenario: A success 1,800 seconds old
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose last success is 1,800 seconds before the evaluation
- **THEN** `RagIngestBehind` does not fire, and it fires with the `repo` label of that repository one minute later

#### Scenario: A stale series with a success 1,650 seconds old
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose last sample is stale and whose last success is 1,650 seconds before the evaluation
- **THEN** `RagIngestBehind` does not fire

#### Scenario: A stale series with a success 2,200 seconds old
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose last sample is stale and whose last success is 2,200 seconds before the evaluation
- **THEN** `RagIngestBehind` fires with the `repo` label of that repository

#### Scenario: A repository that stays late
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with one repository whose last success is 23 hours and 55 minutes old, and another one with a success in each 5 minutes
- **THEN** `RagIngestBehind` fires for the first repository only, and it fires for none of them 10 minutes later
