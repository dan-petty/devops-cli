# Proposal

## Why

The description of the alert `RoadmapServiceJobsFailing` gives a person the Loki query `{namespace="devops"} | json | repo="<repo>" | row="<row>"`. It finds no line, so the alert does not lead to the cause (#11827):

- A JSON line of a pod has no key `row`.
- The record with the error of a failed row comes from `keep_going` in `src/devops_cli/roadmap/sweep.py`. Only the OpenTelemetry handler sends it, so the pod log does not hold it. `docs/CLUSTER.md` and `k8s/README.md` tell the reader to look in the pod log.
- Two more rows of the alert tables have the same defect. `RoadmapServiceRowSuspended` in `docs/CLUSTER.md` tells the reader to search the pod log for the line that suspends the row. `RoadmapServiceRounds` in `k8s/README.md` tells the reader to read the error of a failed row there.

## What Changes

- The alert gives the query of the exported record: `{service_name=~"roadmap-sweep|roadmap-metrics"} |~ "^The (row )?<row> of [^ ]+ (failed|ended)" | repo="<repo>"`.
- `docs/CLUSTER.md` gives the same query, and `k8s/README.md` points to the alert.
- The row `RoadmapServiceRowSuspended` gives the Loki query of its record, and `RoadmapServiceRounds` points to the query of `RoadmapServiceJobsFailing`.

## Capabilities

### Modified Capabilities

- `roadmap-service-alerts`: a new requirement for the query of the alert and for the alert tables.

## Impact

- Code: none. Manifest: `k8s/devops/monitoring/prometheus-rules-values.yaml`, one annotation. The expression, the labels and the fingerprint of the alert do not change.

## Feasibility

The queries ran against the Loki of the cluster over 13 days. The old query found no record, and the new one found each record with its error (`design.md`, Live proof).

## Existing Tool Considered

The alternatives check of the issue found none. The change edits one annotation and two documents. `promtool` checks the text of the annotation.
