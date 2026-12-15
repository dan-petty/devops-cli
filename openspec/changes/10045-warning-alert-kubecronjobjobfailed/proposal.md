# Proposal: #10045

## Why

The warning alert `KubeCronJobJobFailed` stayed active for 1002 minutes after a Job of CronJob `repos-drift` failed (#10045). The Job ends Failed when the drift check finds a row off the baseline or a row that it cannot read, and the CronJob keeps the failed Job for 24 hours through `ttlSecondsAfterFinished` (`k8s/devops/cronjob-repos-drift.yaml:55`). The alert ends only when a later failed Job replaces the failed Job or when someone deletes the failed Job.

The issue names Job `repos-drift-29953661`. That Job no longer exists (`kubectl -n devops get job repos-drift-29953661` returns `NotFound`), because the CronJob keeps one failed Job (`failedJobsHistoryLimit` is unset, so the default is 1) and a later failed Job replaced it. On 2026-12-15 the only Job of `repos-drift` is `repos-drift-29955101` (Failed, `BackoffLimitExceeded`), and `ALERTS{alertname="KubeCronJobJobFailed"}` fires on it. This plan names no Job in advance: the follow-up finds the failed Job at run time.

The nightly Job fails because the check reads each repository as not readable, not because of a drift. The log of `repos-drift-29955101` shows 7 rows of each of 8 repositories and 5 rows of `dan-petty/github-workflows` as `not readable` (the rows Repository, Security, Environment, Release secret, Ruleset, Template pull request and Ready), with the reason `The template at v0.22.0 holds no templates/github-repository.schema.json.` (the older template versions v0.18.2, v0.19.1 and v0.20.0 give the same reason). The warning `RepositorySettingsUnreadable` fires for 9 repositories. Issue #10044 tracks this cause, and it depends on #7497 (OpenTofu replaces the onboard settings rows). This change does not fix the cause. Until #10044 is fixed, the Job fails each night at about 03:41 UTC, and `KubeCronJobJobFailed` fires for about one hour each night and then ends, in place of a day. The alert recurs each night.

## What Changes

- **Job TTL of CronJob `repos-drift`.** `k8s/devops/cronjob-repos-drift.yaml` sets `spec.jobTemplate.spec.ttlSecondsAfterFinished` to `3600` in place of `86400`, and a comment next to the field names the one-hour lifetime of a finished Job. The Job TTL controller deletes a finished failed Job one hour after it ends. The warning has time to fire, and the logs stay readable for one hour. `failedJobsHistoryLimit` stays unset, so the default history limit still deletes a failed Job when a later failed Job replaces it.
- **Related item.** #10044 (`RepositorySettingsUnreadable`) tracks the cause of the nightly failure. It is a related item. This change does not close it and does not change the rows or the exit status of the command.
- **Documents.** None. No document in the tree states the Job lifetime of `repos-drift`.

The change alters a manifest, which a consumer observes, so it carries a spec delta. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repos-drift-alerts`: adds the requirement that CronJob `repos-drift` sets `spec.jobTemplate.spec.ttlSecondsAfterFinished` to `3600`, with the proof of the rendered TTL, the absent history limit, the kubeconform check and the kube-linter check.

## Impact

- A finished Job of CronJob `repos-drift`, successful or failed, expires one hour after it ends in place of 24 hours.
- The manifest does not change an existing Job. A Job copies `ttlSecondsAfterFinished` from the CronJob template when the CronJob makes it, so the existing failed Job `repos-drift-29955101` keeps its TTL of `86400` (`kubectl -n devops get job repos-drift-29955101 -o jsonpath='{.spec.ttlSecondsAfterFinished}'` prints `86400`). The premise that the existing failed Job stays failed as the open alert is removed: a post-release step finds the failed Job at run time and deletes it, as the Workflow follow-up of the tasks names.
- The alert `KubeCronJobJobFailed` recurs each night, for about one hour, until #10044 is fixed.
- The pods, the ServiceAccount, the token permissions, the schedule, the NetworkPolicies, the alerts and the code do not change.

## Feasibility

- The premise of the TTL is confirmed in this tree. `k8s/devops/cronjob-repos-drift.yaml:55` reads `ttlSecondsAfterFinished: 86400`, and `uv run devops kustomize build k8s/devops` renders the CronJob `repos-drift` with that value. The base passes the two manifest checks before the change: `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run kube-linter --hook-stage manual --all-files` each end `Passed`, so they guard against a regression and do not prove the TTL change.
- The premise of the Job result is confirmed in this tree. `k8s/devops/cronjob-repos-drift.yaml:54` sets `backoffLimit: 0`, and `docs/repos/onboard.md:125` says that the command exits 1 on a drift row or a not readable row, so the Job then ends Failed.
- The premise of the TTL controller is the Kubernetes documentation of the Job TTL controller (https://kubernetes.io/docs/concepts/workloads/controllers/job/): it deletes a finished Job one time after the Job ends, when `ttlSecondsAfterFinished` is set. The issue text names the same behavior. The alert rule `KubeCronJobJobFailed` is in dan-petty/homelab, not in this tree, so this plan does not show its expression.
- The premise of the history limit is the Kubernetes documentation of CronJob (https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs): with no `failedJobsHistoryLimit`, the CronJob keeps one failed Job. `k8s/devops/cronjob-repos-drift.yaml` sets no `failedJobsHistoryLimit`, and the live CronJob reports `failedJobsHistoryLimit` 1.
- The post-release cleanup is confirmed as an agent step of `SECURITY.md` (Agent Steps): an agent deletes the old failed Job, and a second agent reviews the result. The release gives the new manifest to the cluster through the Application of `k8s/devops`, and a person takes the release steps.

## Existing Tool Considered

The alternatives check in the issue body (2026-12-15) gives the verdict `none`: no open, maintained tool covers the failed Job lifetime of CronJob `repos-drift`. The open tool Kubernetes itself covers the need: the Job TTL controller deletes a finished Job after `ttlSecondsAfterFinished`, and the CronJob controller applies the history limits. The change edits one field of one existing manifest and adds no code. The written cost is one manifest field, one comment line and one post-release step, which takes minutes and needs no build, test or code to keep. The change deletes no internal code.
