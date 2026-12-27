## ADDED Requirements

### Requirement: The alert on the failed rows leads to the error
The description of `RoadmapServiceJobsFailing` SHALL give a Loki query that finds the exported record with the error of the failed row, for a row of `devops roadmap sweep` and for the row `metrics` of `devops roadmap metrics`. The query SHALL NOT filter on a key `row`, because no log line has it. A row of the alert tables in `docs/CLUSTER.md` and `k8s/README.md` SHALL name a Loki query, and not the pod log, for a record that only the OpenTelemetry handler sends.

#### Scenario: The alert names the failed row in its query
- **WHEN** `promtool test rules` evaluates `RoadmapServiceJobsFailing` of `k8s/devops/monitoring/prometheus-rules-values.yaml` for the row `refine` of `example/app`
- **THEN** the description holds `{service_name=~"roadmap-sweep|roadmap-metrics"} |~ "^The (row )?refine of [^ ]+ (failed|ended)" | repo="example/app"`

#### Scenario: The query finds a failed row of the sweep
- **WHEN** a live check runs the query of the alert in the Loki of the cluster for a row and a repository that failed in the time range
- **THEN** it finds each record of the failure, with the error, also when the failure ended the run

#### Scenario: The query finds a failed metrics run
- **WHEN** a live check runs the query of the alert in the Loki of the cluster for the row `metrics` of a repository whose metrics run failed in the time range
- **THEN** it finds the record in the stream `roadmap-metrics`, with the error

#### Scenario: A suspended row has its record in Loki
- **WHEN** a live check runs the query of the row `RoadmapServiceRowSuspended` of `docs/CLUSTER.md` in the Loki of the cluster for a repository with a row that was suspended in the time range
- **THEN** it finds the record with the causes and the retry time
