# Proposal: #7272

## Why
The Service jobs table links a Job to its work log, but not to its run record. The run record and the routes of the roadmap API exist (#4589, #4586).

## What Changes
- `ServiceSpec` gets the optional field `roadmap_api_url`.
- When the field is set, the job column of the Service jobs table has a second link, `Open the run record`, to `<url>/api/v1/roadmap/runs/${__value.raw}?repo=<owner>/<repo>`.
- When it is empty, the table has no run link.

## Capabilities
- `service-jobs-run-link` (new).

## Impact
Generated Service dashboards only. No route and no run record change.

## Feasibility
The routes `GET /api/v1/roadmap/runs/{run_id}` exist in `src/devops_cli/server/routes/roadmap_api.py`. The job column holds the Job name, which is the run id.

## Existing Tool Considered
Grafana data links through `grafana_foundation_sdk`. No new tool.
