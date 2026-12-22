# Proposal: #4575

## Why
`deployment/roadmap-service` still mounted the ReadWriteOnce `local-path` claim `roadmap-service-home`, ran 1 replica with no PodDisruptionBudget, and kept a 720 s `terminationGracePeriodSeconds` for a round drain and Lease release that no longer run after #4574.

## What Changes
- Run 2 stateless replicas of `deployment/roadmap-service` with `RollingUpdate` (`maxSurge: 1`, `maxUnavailable: 0`), `topologySpreadConstraints`, and `podAntiAffinity` on `kubernetes.io/hostname`.
- Add `k8s/devops/roadmap-service/pdb.yaml` (`PodDisruptionBudget`, `minAvailable: 1`, `unhealthyPodEvictionPolicy: AlwaysAllow`).
- Replace the `roadmap-service-home` PVC mount in `deployment.yaml` with `emptyDir: {}` while keeping `pvc.yaml` and the admission rule for the remaining readers (`cronjob-scan-run.yaml`, `workflowtemplate-roadmap-sweep.yaml`, `workflowtemplate-roadmap-metrics.yaml`, `workflowtemplate-review-data.yaml`).
- Drop the round drain wait, cut wait, and Lease release from `ServiceManager.drain_and_stop` and lower `CONST_SERVICE_STOP_GRACE_SECONDS` and `terminationGracePeriodSeconds` to `85`.
- Remove the RL1 exception from `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md`, and `k8s/README.md`, and cite the two-instance deduplication test under IN1.

## Capabilities
- `roadmap-service`: stateless multi-replica webhook router compliant with RL1 and IN1.

## Impact
- Zero-downtime webhook handling during rollouts and node drains.
- One extra router pod at existing requests/limits.
- Pending an agent after release: delete one router pod while a unit runs and run `kubectl -n devops rollout restart deployment/roadmap-service`, confirming >= 1 available replica and 0 failed webhook deliveries.

## Feasibility
Confirmed against HEAD after #4574 (#10978), #4563, and #4567 merged: `serve --service` passes no `rows_lease` or lane jobs, `role.yaml` holds no `leases` rule, and `admissionpolicy.yaml` permits `home` as `emptyDir`.

## Existing Tool Considered
Kubernetes `Deployment` `RollingUpdate`, `PodDisruptionBudget`, `topologySpreadConstraints`, and `podAntiAffinity`, plus `uvicorn.Server.shutdown` graceful HTTP drain (in-use).
