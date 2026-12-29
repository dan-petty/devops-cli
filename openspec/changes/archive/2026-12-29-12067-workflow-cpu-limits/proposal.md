# Proposal: #12067

## Why

Several containers in `k8s/devops/` WorkflowTemplates and CronJobs experience heavy CFS CPU throttling, exceeding target T3 of `docs/guidelines/kubernetes.md` (`< 25%` of CFS periods throttled over 7 days, #12067):
- `publish` (`workflowtemplate-roadmap-implement.yaml`, `runner-sizes/base/cronjob-runner.yaml`, `workflowtemplate-roadmap-resolve.yaml`): `limits.cpu: "1"` hit `87.7%` throttling over 24 h (`56.9%` over 7 d; `1,636 ms` mean wait/period).
- `prepare` (`runner-sizes/base/cronjob-runner.yaml`, `workflowtemplate-roadmap-resolve.yaml`): `limits.cpu: "1"` hit `58.5%` throttling over 24 h (`36.0%` over 7 d; `1,229 ms` mean wait/period).
- `clone` (`cronjob-research-sweep.yaml`): `limits.cpu: "1"` hit `29.8%` throttling over 24 h (`906 ms` mean wait/period).
- `roadmap-incident` (`cronjob-roadmap-incident.yaml`): `limits.cpu: "500m"` hit `42.0%` throttling over 7 d (`78.9 ms` mean wait/period).

## What Changes

- Raise `limits.cpu` from `"1"` to `"4"` on `publish` in `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/runner-sizes/base/cronjob-runner.yaml`, and `k8s/devops/workflowtemplate-roadmap-resolve.yaml`.
- Raise `limits.cpu` from `"1"` to `"4"` on `prepare` in `k8s/devops/runner-sizes/base/cronjob-runner.yaml` and `k8s/devops/workflowtemplate-roadmap-resolve.yaml`.
- Raise `limits.cpu` from `"1"` to `"2"` on `clone` in `k8s/devops/cronjob-research-sweep.yaml`.
- Raise `limits.cpu` from `"500m"` to `"2"` on `roadmap-incident` in `k8s/devops/cronjob-roadmap-incident.yaml`.

The change fits one pull request.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `argo-workflow-templates`: raise CPU limits on throttled roadmap workflow and CronJob containers while keeping CPU requests unchanged.

## Impact

- Reduces CFS CPU throttling on roadmap prepare, publish, research-sweep clone, and incident-check containers without increasing CPU requests or changing node scheduling capacity.
- Rollback reverts the five manifest files in `k8s/devops/`.

## Feasibility

**Premise verdict:** holds

- Live Prometheus 24 h and 7 d CFS throttling queries on 2026-12-29 confirmed `publish` at `87.7%` (`1,636 ms` wait), `prepare` at `58.5%` (`1,229 ms` wait), `clone` at `29.8%` (`906 ms` wait), and `roadmap-incident` at `42.0%` (`78.9 ms` wait).
- Every edited manifest already sets explicit `resources.requests.cpu` and `resources.limits.cpu` and passes `devops k8s lint k8s/devops` and `argo lint --offline`.

## Existing Tool Considered

Kubernetes container CPU limits cover the need. No Python code is added or removed.
