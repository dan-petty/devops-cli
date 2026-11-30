## ADDED Requirements

### Requirement: The lag alert fires on a missing freshness series
The `RagIngestBehind` alert MUST fire when Prometheus has no series `devops_cli_rag_ingest_last_success_timestamp_seconds`, as before the first ingest run that reports a success. Its annotations MUST name the repository when the alert has a `repo` label, and MUST say that the series is missing when it has none.

#### Scenario: No freshness series
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with no series of the freshness metric
- **THEN** `RagIngestBehind` fires with no `repo` label, and its description says that Prometheus has no series `devops_cli_rag_ingest_last_success_timestamp_seconds`

#### Scenario: Stale success of a repository
- **WHEN** `promtool test rules` evaluates the group with a freshness series of one repository that is older than 360 seconds
- **THEN** `RagIngestBehind` fires with the `repo` label of that repository

#### Scenario: Recent success
- **WHEN** `promtool test rules` evaluates the group with a freshness series that each run moves to the time of its evaluation
- **THEN** `RagIngestBehind` does not fire
