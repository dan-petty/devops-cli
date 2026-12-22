# Proposal: #4574

## Why
The roadmap Service ran a background polling loop (`RepoWorker`, `_tick_loop`, `_poll`) with a Kubernetes Lease (`roadmap-service-rows`). This kept state and batch work inside the webhook server pod instead of scheduled Argo Workflows and Valkey locks (#4517, ADR 0049, ADR 0077).

## What Changes
- Add `src/devops_cli/roadmap/sweep.py` with `SWEEP_ROWS`, a non-blocking Valkey lock (`lock:sweep:<repo>`) that renews during the pass and exits 75 when held, deterministic 5-minute workflow submission, and `run_metrics_sweep` (reads GitHub and Cloudflare status once per cycle).
- Add `devops roadmap sweep` and `devops roadmap metrics` commands with `--dry-run` and `--skip-if-paused`.
- Add `k8s/devops/{workflowtemplate,cronworkflow}-roadmap-{sweep,metrics}.yaml`, fail-closed `NetworkPolicy` `roadmap-sweep-egress`, and `~roadmap:v1:lock:sweep:*` on ACL user `sweep`.
- Flip `roadmap.split.mode` to `"on"` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`.
- Remove Lease rules from `k8s/devops/roadmap-service/role.yaml`, remove `RepoWorker`, `_tick_loop`, `_poll`, `rows_lease_of_pod`, `service_lanes`, `service_jobs`, `service_job`, `lane_of_row`, `routed_lanes`, and `CONST_SERVICE_METRIC_QUEUE_DEPTH`.
- Replace `RoadmapServiceLaneStalled` with `RoadmapSweepStalled` and drop the `lane` label from `repo_lane_row:devops_cli_service_jobs_total:increase1h` and the Service failure alerts.

## Capabilities
- `roadmap-service-alerts`: Updated alert rules and dead-man sweep alert.

## Impact
Webhook deliveries now submit `roadmap-sweep` Workflows instead of waking in-process lanes. `devops/valkey-roadmap-auth` `users.acl` was rotated live in the cluster. Obsolete lane/worker tests are removed or updated.

## Feasibility
Verified against the live homelab cluster (`valkey-roadmap`, `roadmap-service`, `brain-mcp` healthy after ACL rotation), `kubectl kustomize k8s/devops`, `kubeconform`, `argo lint --offline`, `promtool`, and `pytest`.

## Existing Tool Considered
Uses Argo Workflows (`CronWorkflow` with `concurrencyPolicy: Forbid` and mutexes) and Valkey (`SET NX PX` via `record_lock.py`) directly.
