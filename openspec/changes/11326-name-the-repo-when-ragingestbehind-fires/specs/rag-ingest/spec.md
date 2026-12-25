## MODIFIED Requirements

### Requirement: The lag alert fires on a missing freshness series
The `RagIngestBehind` alert MUST fire with no `repo` label when Prometheus holds no sample of `devops_cli_rag_ingest_last_success_timestamp_seconds` in the last hour, as before the first ingest run that reports a success. Its annotations MUST name the repository when the alert has a `repo` label, and MUST say that the last hour holds no sample of the series when it has none.

#### Scenario: No freshness series
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with no series of the freshness metric
- **THEN** `RagIngestBehind` fires with no `repo` label, and its description says that Prometheus has no sample of `devops_cli_rag_ingest_last_success_timestamp_seconds` in the last hour

#### Scenario: Samples only older than the lookback
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose samples are all older than one hour
- **THEN** `RagIngestBehind` fires with no `repo` label, and its description says that Prometheus has no sample of `devops_cli_rag_ingest_last_success_timestamp_seconds` in the last hour

#### Scenario: Stale success of a repository
- **WHEN** `promtool test rules` evaluates the group with a freshness series of one repository that is older than 360 seconds
- **THEN** `RagIngestBehind` fires with the `repo` label of that repository

#### Scenario: Recent success
- **WHEN** `promtool test rules` evaluates the group with a freshness series that each run moves to the time of its evaluation
- **THEN** `RagIngestBehind` does not fire

## ADDED Requirements

### Requirement: The lag alert reads the freshness series over a one-hour lookback
The `RagIngestBehind` rule SHALL read `devops_cli_rag_ingest_last_success_timestamp_seconds` with a lookback of one hour in both parts of its expression, so a repository whose last success is older than 360 seconds fires with its `repo` label also when Prometheus holds no sample in the last 5 minutes.

#### Scenario: A stale series with a success 330 seconds old
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose last sample is stale and whose last success is 330 seconds before the evaluation
- **THEN** `RagIngestBehind` does not fire

#### Scenario: A stale series with a success 700 seconds old
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose last sample is stale and whose last success is 700 seconds before the evaluation
- **THEN** `RagIngestBehind` fires with the `repo` label of that repository
