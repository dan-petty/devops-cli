# Tasks

## 1. The query

Kind: other. Changes: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/`.

- [x] 1.1 Give the query of the exported record in the alert, and the same text in the promtool cases.
  - Verification: `promtool test rules` passes for `roadmap_service_tests.yaml` and `roadmap_row_pods_tests.yaml`.
  - Verification: the query finds the failed rows in the Loki of the cluster (`design.md`, Live proof).

## 2. The documents

Kind: other. Changes: `docs/CLUSTER.md`, `k8s/README.md`.

- [x] 2.1 Name the Loki query in the rows `RoadmapServiceJobsFailing`, `RoadmapServiceRowSuspended` and `RoadmapServiceRounds` of the alert tables.
  - Verification: `$ ! git grep -n -F "grep 'rounds in a row'" -- docs/ k8s/`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that holds the change and #11835, take the repository and the row of a `devops_cli_service_jobs_total{result="error"}` series of the last day, run the query of the alert in Loki, and post the result (expected: the record with the error) in one comment on #11827.
