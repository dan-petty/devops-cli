# Design

## Context

See `proposal.md` - Why. CronJob `repos-drift` runs `devops repos onboard --all --plan` each night (`k8s/devops/cronjob-repos-drift.yaml:45`). The command exits 1 on a drift row or a not readable row (`docs/repos/onboard.md:125`), and `backoffLimit: 0` (`k8s/devops/cronjob-repos-drift.yaml:53`) makes the Job Failed after one attempt. The field `ttlSecondsAfterFinished` is `86400` at `k8s/devops/cronjob-repos-drift.yaml:55`. The CronJob sets no history limit.

`docs/guidelines/kubernetes.md:99` asks each Job to set `activeDeadlineSeconds`, `backoffLimit` and `ttlSecondsAfterFinished`, and the kube-linter check `job-ttl-seconds-after-finished` refuses a CronJob Job template with a TTL. The manifest carries the annotation `ignore-check.kube-linter.io/job-ttl-seconds-after-finished` (`k8s/devops/cronjob-repos-drift.yaml:33`), as CronJob `roadmap-incident` does with TTL `3600` (`k8s/devops/cronjob-roadmap-incident.yaml:58`).

## Goals / Non-Goals

**Goals:**
- Delete a finished failed Job of CronJob `repos-drift` one hour after it ends, without a manual step.
- Keep the logs and the failed Job status readable for one hour after the failure.
- Delete the existing failed Job `repos-drift-29953661` after the release.

**Non-Goals:**
- Change the rows or the exit status of `devops repos onboard --all --plan`.
- Change the alerts `RepositorySettingsDrift`, `RepositorySettingsUnreadable` and `RepositoryDriftCheckStopped`.
- Fix the drift that failed the Job.
- Change the TTL of another CronJob in `k8s/devops/`.

## Decisions

### Set `ttlSecondsAfterFinished` to `3600`

Replace `86400` with `3600` at `k8s/devops/cronjob-repos-drift.yaml:55`. The job runs once each day at 03:41 UTC, so the failed Job of a night stays for the same morning, and it expires long before the next run. The warning `KubeCronJobJobFailed` has a 15-minute threshold (issue #10045), so the one-hour TTL gives the warning time to fire. The kube-state-metrics series of the Job and the logs also stay for one hour.

### Delete the existing failed Job after the release

A change of the CronJob template changes only new Jobs. The Job `repos-drift-29953661` already exists with the old TTL of 86400 seconds and stays failed. The post-release step deletes it with `kubectl -n devops delete job repos-drift-29953661 --ignore-not-found=true`. `KubeCronJobJobFailed` reads the failed Job series, so the alert ends when the Job is gone.

## Rejected alternatives

- **Set `failedJobsHistoryLimit` to `0`.** The CronJob controller deletes the failed Job as soon as the next run starts or at once, so the logs of the failure are lost before an operator can read them, and the warning for 15 minutes can stay silent (issue #10045 gives the 15-minute threshold). The issue text also names the history limit as the condition that keeps the alert active.
- **Delete the existing Job only, with no manifest change.** The next failed Job keeps `ttlSecondsAfterFinished: 86400` (`k8s/devops/cronjob-repos-drift.yaml:55`) and fires `KubeCronJobJobFailed` again for most of a day.
- **Remove the TTL field.** The kube-linter check `job-ttl-seconds-after-finished` refuses a CronJob Job template with a TTL, and `docs/guidelines/kubernetes.md:99` asks each Job to set one. The manifest carries the ignore annotation (`k8s/devops/cronjob-repos-drift.yaml:33`), so the field stays.
- **Change the command exit status to 0 on a drift row.** The command uses exit 1 as the result of a drift row, and the alert `RepositorySettingsDrift` reads its gauge (`docs/repos/onboard.md:125`). That change is outside this issue.

## Risks / Trade-offs

- **The alert `KubeCronJobJobFailed` still fires for each failed Job.** The change makes the warning end after one hour, not stop it. A real drift still fails the Job by design. → This is the intended behavior; the warning gives one hour to read the logs.
- **The TTL field is an ignore in kube-linter.** The ignore annotation already exists and keeps the field. → The two manifest checks still run and pass on every change.
- **The existing failed Job stays until the post-release step.** → The Workflow follow-up of `tasks.md` names the exact command and the result.

## Migration Plan

1. Merge the manifest change and let Argo CD sync `devops` from `k8s/devops`.
2. After the release is deployed, an agent runs `kubectl -n devops delete job repos-drift-29953661 --ignore-not-found=true`.
3. The agent confirms that `kubectl -n devops get job repos-drift-29953661` returns `NotFound` and that `KubeCronJobJobFailed` for `repos-drift` is not active.
4. Rollback: set `ttlSecondsAfterFinished` back to `86400`. No data migration is necessary.

## Open Questions

- Which row or rows failed Job `repos-drift-29953661`, and is a drift fix necessary? The issue does not give the log of the Job. The fix of the drift, if any, is a separate item, and this change does not include it.
