# Proposal: #10254

## Why

The warning alert `KubeCronJobJobFailed` stayed active for 157 minutes after Job `openrouter-reconcile-29956397` of CronJob `openrouter-reconcile` in namespace `devops` failed (#10254). The alert fires on a failed Job, and it ends only when a later failed Job replaces the failed Job or when someone deletes the failed Job. CronJob `openrouter-reconcile` sets `ttlSecondsAfterFinished` to `86400` (`k8s/devops/cronjob-openrouter-reconcile.yaml:36`), so a finished failed Job stays in the namespace for 24 hours and keeps the alert active.

The issue names Job `openrouter-reconcile-29956397`. The plan names no Job in advance. The post-release step finds each failed Job at run time by label.

## What Changes

- **Job TTL of CronJob `openrouter-reconcile`.** `k8s/devops/cronjob-openrouter-reconcile.yaml` sets `spec.jobTemplate.spec.ttlSecondsAfterFinished` to `3600` in place of `86400`, and one comment line next to the field names the one-hour lifetime of a finished Job. The Job TTL controller deletes a finished failed Job one hour after it ends. The warning has time to fire, and the logs stay readable for one hour. `failedJobsHistoryLimit` stays unset, so the default history limit of one failed Job still applies.
- **Existing failed Job.** A change of the CronJob template changes only new Jobs. The failed Job that exists before the release keeps the TTL that it got from the old template. The post-release step lists the Jobs of CronJob `openrouter-reconcile` by label, deletes each Job with status Failed, and confirms that the warning alert query returns no series. The Workflow follow-up of the tasks gives the commands.
- **Related item.** #10273 records the cause of the Job failure. It is a separate item. This change does not close it and does not change the reconciliation or the exit status of the command.
- **Documents.** The `OpenRouterReconcileJobFailed` row of `k8s/README.md` says that the Job stays for one hour, so that alert also ends then, and that the log is in Loki after that hour. The rule of that alert does not change.

The change alters a manifest, which a consumer observes, so it carries a spec delta. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `openrouter-spend-reconcile`: adds the requirements that CronJob `openrouter-reconcile` sets `spec.jobTemplate.spec.ttlSecondsAfterFinished` to `3600` and keeps `failedJobsHistoryLimit` unset, with the proof of the rendered TTL, the history limit, the kubeconform check and the kube-linter check.

## Impact

- A finished Job of CronJob `openrouter-reconcile`, successful or failed, expires one hour after it ends in place of 24 hours.
- The manifest does not change a Job that exists before the release. The post-release step finds each failed Job by label at run time and deletes it.
- The warning alert still fires when a reconciliation Job fails. The change makes the warning end after one hour in place of 24 hours.
- The command args, schedule, pod template, ServiceAccount, network policy, alert rule and code do not change.

## Feasibility

- The premise of the TTL is confirmed in this tree with `devops-cli 0.371.2` and `yq v4.55.1`. `k8s/devops/cronjob-openrouter-reconcile.yaml:36` reads `ttlSecondsAfterFinished: 86400`, and `uv run devops kustomize build k8s/devops | yq -r 'select(.kind == "CronJob" and .metadata.name == "openrouter-reconcile") | .spec.jobTemplate.spec.ttlSecondsAfterFinished'` prints `86400`. The acceptance command with `== 3600` exits 1 with `Error: no matches found`. CronJob `repos-drift` uses the same one-hour value at `k8s/devops/cronjob-repos-drift.yaml:56`.
- The premise of the history limit is confirmed in this tree. The manifest sets no `failedJobsHistoryLimit` (`k8s/devops/cronjob-openrouter-reconcile.yaml:23-38`), and the rendered CronJob passes `select(.spec | has("failedJobsHistoryLimit") | not)`. The Kubernetes documentation of CronJob gives the default `failedJobsHistoryLimit` of 1 (https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/).
- The premise of the TTL controller is the Kubernetes documentation of Jobs (https://kubernetes.io/docs/concepts/workloads/controllers/job/): the Job TTL controller deletes a finished Job after the `ttlSecondsAfterFinished` time of the Job. The issue text names the same behavior. A Job gets `ttlSecondsAfterFinished` from the CronJob template when the CronJob creates the Job, so the template change applies to later Jobs and not to an existing Job. The alert rule `KubeCronJobJobFailed` is in dan-petty/homelab, not in this tree, so this plan does not show its expression.
- The label of the Jobs is confirmed in this tree. The CronJob template labels the Job with `app.kubernetes.io/name: openrouter-reconcile` (`k8s/devops/cronjob-openrouter-reconcile.yaml:31`), so the query `kubectl -n devops get jobs -l app.kubernetes.io/name=openrouter-reconcile` selects the Jobs of this CronJob.
- The query command of the post-release step exists in this tree. `devops prometheus query` is at `src/devops_cli/commands/prometheus.py:118` and in `docs/commands/prometheus.md:9`.
- The two manifest checks pass before the change: `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run kube-linter --hook-stage manual --all-files` each end `Passed` with `pre-commit 4.7.0`. They guard against a regression and do not prove the TTL change.
- The planning environment has no cluster connection, so this plan does not re-verify the live Job `openrouter-reconcile-29956397` or the live alert state. The issue text gives them. The plan does not depend on a Job name that exists before the release.

## Existing Tool Considered

The alternatives check in the issue body (2026-12-16) found no separate tool. Kubernetes is the open, maintained tool that covers the need. The Job TTL controller deletes a finished Job after `ttlSecondsAfterFinished`, and the CronJob controller applies the default `failedJobsHistoryLimit` of 1. The change edits one existing manifest field and adds one comment line. It adds no code and no test, so the written build cost is zero tokens and zero elapsed time, and no code needs keeping or fixing. The change deletes no internal code.
