# Proposal: #11120

## Why
`RoadmapSweepStalled` cannot fire (#11120). The sweep moved from the Service to the pods of the Workflow `roadmap-sweep`, but it still writes its success time to the registry of the Service's `/metrics`. Prometheus does not scrape a sweep pod, so the value is lost.

## What Changes
- Capability `metric-instruments`: the sweep success time is a declared gauge, and each sweep pod sends it over OTLP. A second gauge holds the time at which the maintenance pause last stopped a scheduled run.
- Capability `roadmap-service-alerts`: `RoadmapSweepStalled` reads the repositories of `service.repos`, stays quiet for a maintenance pause, and does not end during a long stall.
- Capability `roadmap-service-webhooks`: the count of unresolved webhook deliveries, which only the sweep pod writes, goes over OTLP too.

## Capabilities
- Modified: `metric-instruments`, `roadmap-service-alerts`, `roadmap-service-webhooks`.

## Impact
The alert can fire for the first time. It fires 40 minutes after the last complete sweep of a repository, or after 25 minutes for a repository that never had one. The change adds one series for each swept repository and pod, and fits one pull request.

## Feasibility
- Prometheus held no series of the gauge in the 7 days before the change, but it held other gauges of the sweep pods with `job="roadmap-sweep"` and the full repository name in `repo`.
- `devops_cli_rag_ingest_last_success_timestamp_seconds` has the same unit `s` and keeps its name in Prometheus, so the exporter adds no suffix.
- In 24 hours, 63 sweep pods ended with the status `terminated`. Prometheus holds the gauges that these pods sent for their earlier repositories.

## Existing Tool Considered
The change uses the OpenTelemetry export that each devops process has. It adds no program and no library.
