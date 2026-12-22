# Design

## Decisions
- Use `emptyDir: {}` for `/home/devops` on `deployment/roadmap-service` instead of dropping the mount so `readOnlyRootFilesystem: true` and `DEVOPS_CLI_DATA_DIR=/home/devops/.data` remain safe while removing the `roadmap-service-home` PVC dependency.
- Keep `pvc.yaml` and the claim rule in `admissionpolicy.yaml` because `cronjob-scan-run.yaml`, `workflowtemplate-roadmap-sweep.yaml`, `workflowtemplate-roadmap-metrics.yaml`, and `workflowtemplate-review-data.yaml` still mount `roadmap-service-home`.
- Set both `topologySpreadConstraints` (`whenUnsatisfiable: ScheduleAnyway`) and `podAntiAffinity` (`preferredDuringSchedulingIgnoredDuringExecution`) on `kubernetes.io/hostname` so pods spread across nodes and KubeLinter `no-anti-affinity` passes.
- Set `unhealthyPodEvictionPolicy: AlwaysAllow` on `pdb.yaml` to satisfy KubeLinter `pdb-unhealthy-pod-eviction-policy`.
- Simplify `ServiceManager.drain_and_stop` to close shared windows, cancel background tasks, stop workers without joining, and skip Lease release; `uvicorn.Server.shutdown` already drains open HTTP requests before lifespan shutdown runs.

## Rejected alternatives
- Keep `roadmap-service-home` PVC and 1 replica: blocks PDB and stops webhooks on node drain.
- Delete `pvc.yaml` in this PR: breaks active scan/sweep/metrics/review-data manifests.
- Re-implement HTTP request counting in `drain_and_stop`: duplicates `uvicorn.Server.shutdown`.
