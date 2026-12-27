## ADDED Requirements

### Requirement: The lag alert fires 30 minutes after the last success
The `RagIngestBehind` rule SHALL read `devops_cli_rag_ingest_last_success_timestamp_seconds` with a lookback of one hour in both parts of its expression. A repository whose last success is older than 1,800 seconds SHALL fire with its `repo` label, also when Prometheus holds no sample in the last 5 minutes. A pass takes one repository after the other, and the files of a merge take 3 to 10 minutes, so the rule SHALL NOT fire at a shorter gap.

#### Scenario: A success 1,800 seconds old
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose last success is 1,800 seconds before the evaluation
- **THEN** `RagIngestBehind` does not fire, and it fires with the `repo` label of that repository one minute later

#### Scenario: A stale series with a success 1,650 seconds old
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose last sample is stale and whose last success is 1,650 seconds before the evaluation
- **THEN** `RagIngestBehind` does not fire

#### Scenario: A stale series with a success 2,200 seconds old
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose last sample is stale and whose last success is 2,200 seconds before the evaluation
- **THEN** `RagIngestBehind` fires with the `repo` label of that repository

## MODIFIED Requirements

### Requirement: Lag alert
The stack MUST ship a `RagIngestBehind` alert on the ingest freshness metric.

#### Scenario: Alert rule present
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml` and `promtool test rules` runs `tests/fixtures/prometheus_rules/rag_ingest_tests.yaml`
- **THEN** `RagIngestBehind` validates and fires after 30 minutes without a success

### Requirement: The lag alert fires on a missing freshness series
The `RagIngestBehind` alert MUST fire with no `repo` label when Prometheus holds no sample of `devops_cli_rag_ingest_last_success_timestamp_seconds` in the last hour, as before the first ingest run that reports a success. Its annotations MUST name the repository when the alert has a `repo` label, and MUST say that the last hour holds no sample of the series when it has none.

#### Scenario: No freshness series
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with no series of the freshness metric
- **THEN** `RagIngestBehind` fires with no `repo` label, and its description says that Prometheus has no sample of `devops_cli_rag_ingest_last_success_timestamp_seconds` in the last hour

#### Scenario: Samples only older than the lookback
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose samples are all older than one hour
- **THEN** `RagIngestBehind` fires with no `repo` label, and its description says that Prometheus has no sample of `devops_cli_rag_ingest_last_success_timestamp_seconds` in the last hour

#### Scenario: Stale success of a repository
- **WHEN** `promtool test rules` evaluates the group with a freshness series of one repository that is older than 1,800 seconds
- **THEN** `RagIngestBehind` fires with the `repo` label of that repository

#### Scenario: Recent success
- **WHEN** `promtool test rules` evaluates the group with a freshness series that each run moves to the time of its evaluation
- **THEN** `RagIngestBehind` does not fire

## REMOVED Requirements

### Requirement: The lag alert reads the freshness series over a one-hour lookback
**Reason**: Its limit of 360 seconds is shorter than a normal pass (#11887).
**Migration**: The requirement "The lag alert fires 30 minutes after the last success" keeps the lookback and holds the new limit.
