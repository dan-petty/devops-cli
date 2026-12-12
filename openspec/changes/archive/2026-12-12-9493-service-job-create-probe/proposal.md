# Proposal: #9493

## Why
No check applies the ValidatingAdmissionPolicy `roadmap-service-jobs` to the Jobs that the Service makes from CronJobs `devops-cli-runner` and `roadmap-stage` (#9493). A template change that the policy refuses passes review and the checks, and fails only when the Service creates the Job. This gap caused P0 #9486: the API server refused each stage Job of the Service for about 18 hours, and no alert named the refusal. The owner comments of the issue put the check in `roadmap-service`: the Service sends the request as its own ServiceAccount, so the policy matches it and the check needs no impersonation right.

## What Changes
- `src/devops_cli/roadmap/stage/stage_submit.py`: a pure stage builder, `stage_job_call`, that `_submit` and the probe both call.
- `src/devops_cli/roadmap/implement/implement_submit.py`: a pure `implement_unit` that `_create` and the probe both call.
- `src/devops_cli/k8s/cluster_job_api.py`: `ClusterJobs.create` takes `dry_run` and passes `dry_run="All"` to the API. A create that the API refuses with HTTP 403 or 422 raises `ClusterJobRefusedError`, a subclass of `ClusterJobError` that holds the status.
- `src/devops_cli/roadmap/job_probe.py` (new): one dry-run create for each Job kind, and the gauge `devops_cli_service_job_create_refused{row, repo}` that a probe and a real create set.
- `src/devops_cli/server/service.py`: the Service starts the probe when it starts its rows, before it starts a worker and outside the round hold, and then runs it every hour.
- `k8s/devops/monitoring/prometheus-rules-values.yaml`: the critical alert `RoadmapServiceJobCreateRefused`.
- `k8s/devops/roadmap-service/admissionpolicy.yaml`: text only. The message of the `valueFrom` rule names Secret `valkey-roadmap-auth`, and a comment line of 129 characters is wrapped. No CEL expression changes and no rule loosens.
- `docs/CLUSTER.md`, `k8s/README.md`: the probe, the gauge and the alert replace the manual dry-run step. The Runner Jobs table and the admission-policy text name the three pinned paths and the Secret of each variable.
- Spec: the new capability `roadmap-service-job-probe`, one ADDED requirement of `roadmap-service-alerts`, and one MODIFIED requirement of `roadmap-stage/job`. Each is an observable behavior or a manifest, so each carries a delta.

## Capabilities
New: `roadmap-service-job-probe`. Added: one requirement of `roadmap-service-alerts`. Modified: the requirement "The admission policy admits a stage Job of the Service with its own rules" of `roadmap-stage/job`.

## Impact
The Service makes 7 more requests each hour and one set at start. A dry-run create makes no Job and no pod, and it claims no item. The Role `roadmap-service-jobs` already grants `create` on `jobs`. The probe finds a refusal after the sync, not before the merge. The change of the policy text edits the live policy object, so the pull request stays a draft until the owner accepts it.

The change fits one pull request: about 250 source lines, 300 test lines, 1 alert rule and the documents.

## Feasibility
The owner comment of the issue gives a read-only proof of 2026-12-11: a stage Job built with `build_job` and `stage_job_env` got `Forbidden` from `roadmap-service-jobs` when sent as the Service ServiceAccount with `--dry-run=server`. The client library of the repository has the argument: `create_namespaced_custom_object` takes `dry_run` (kubernetes 37.0.3). The policy selects stage rules by the name prefix `devops-cli-stage-` (`admissionpolicy.yaml`, variable `stage`) and needs `--job-item` to match `^[1-9][0-9]*$`, so the probe uses the item 1 for the stage kind.

## Existing Tool Considered
The kubernetes client `dry_run="All"` and `prometheus_client` gauges through `GLOBAL_METRICS`: the API server evaluates the live policy, so no copy of the CEL rules exists. Kyverno CLI and a CEL runner (form 2 of the issue) are not in the devtools image and would find the defect before the merge only; they stay outside this change. Built code: about 550 lines (250 source, 300 test), about 1M tokens and 3 to 4 agent hours. This change deletes no code, but it corrects the docstring of `runner_job` about the gate check that #8041 removed.
