# Proposal: keep a record of each Service Job run (#4589)

## Why

Kubernetes deletes each Job of the roadmap Service 24 hours after its end, and the Service deletes a stale Job before that. Then a person and a dashboard cannot see what ran, for how long, at what cost and why it stopped. ADR 0029 names the routes `GET /api/v1/roadmap/runs` and `/runs/{run_id}`, and #4586 did not build them.

## What Changes

- The launch seam (`roadmap/job_launcher.py`) writes the start record of each Job that it creates, with the uid of the Job as the run id.
- The agent phase of `fix-checks`, `fix-conflict`, `review` and `docs-audit` counts its model requests, tokens and tool calls. `publish`, the last container, writes them as the termination message of the pod.
- The `recover` row of the Service writes the end of each open record: the end time, the Job state and the counts, or `gone`.
- The read API serves the records on `/runs` and `/runs/{run_id}`, each with a Tempo link and a Loki link at `grafana.url`.
- The ACL user `router` of `valkey-roadmap` gets the key patterns `~roadmap:v1:run:*` and `~roadmap:v1:runs:*`.

## Capabilities

### New Capabilities

- `roadmap-run-records`

### Modified Capabilities

- `roadmap-read-api`

## Impact

- Code: `roadmap/run_record.py`, `roadmap/phases/run_counts.py`, `roadmap/job_launcher.py`, `roadmap/phases/agent.py`, the 4 steps with phases, `k8s/cluster_job_api.py`, `server/roadmap_reader.py`, `server/routes/roadmap_api.py`, `k8s/cluster_secrets.py`.
- Documents: `docs/CLUSTER.md`, `docs/roadmap/service-api.openapi.json`.
- Cluster: before the merge, an agent pushes `devops/valkey-roadmap-auth`, and the push restarts `valkey-roadmap` and the Service.

## Feasibility

The source confirms the premise for each row that the Service launches as a Job: `fix-checks`, `fix-conflict`, `docs-audit`, `infra-plan`, `infra-apply` and `review` call `launch()`.

The issue also names the stage and implement rows as Jobs. That is no longer true: `stage_submit.py` and `implement_submit.py` now call `create_workflow`, as intake, refine and alternatives do. Their records belong to #8878.

The review scan Job (`launch_scan`) gets no record: no code creates a `ClusterReviewScanner`, and the Job has no label `app.kubernetes.io/managed-by`.

The infra rows make no model request, so their records hold no counts.

## Existing Tool Considered

Valkey hashes and sorted sets with a TTL hold the records, the Kubernetes API gives the uid and the termination message, and the spend ledger (`observe_llm_calls`) gives the counts. MLflow, Langfuse and the Argo Workflows archive need a second store and have no key by Job uid (see the issue).
