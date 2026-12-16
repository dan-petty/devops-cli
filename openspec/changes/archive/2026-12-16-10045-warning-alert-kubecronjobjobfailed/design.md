# Design

## Context

See `proposal.md` - Why. CronJob `repos-drift` runs `devops repos onboard --all --plan` each night (`k8s/devops/cronjob-repos-drift.yaml:82-89`). The command exits 1 on a drift row or a not readable row (`docs/repos/onboard.md:125`), and `backoffLimit: 0` (`k8s/devops/cronjob-repos-drift.yaml:54`) makes the Job Failed after one attempt. The field `ttlSecondsAfterFinished` is `86400` at `k8s/devops/cronjob-repos-drift.yaml:55`. The CronJob sets no history limit, so the default `failedJobsHistoryLimit` of 1 applies.

The cause of the failure is not a drift. The log of the Job `repos-drift-29955101` shows 7 rows of each of 8 repositories and 5 rows of `dan-petty/github-workflows` as `not readable` (reason: `The template at v0.22.0 holds no templates/github-repository.schema.json.`), and #10044 tracks it. See Open Questions.

`docs/guidelines/kubernetes.md:99` asks each Job to set `activeDeadlineSeconds`, `backoffLimit` and `ttlSecondsAfterFinished`, and the kube-linter check `job-ttl-seconds-after-finished` flags a Job that a CronJob manages and that sets `ttlSecondsAfterFinished` (`kube-linter checks list`: "Unset CronJob.Spec.JobTemplate.Spec.ttlSecondsAfterFinished"). The manifest carries the annotation `ignore-check.kube-linter.io/job-ttl-seconds-after-finished` (`k8s/devops/cronjob-repos-drift.yaml:33-35`), which keeps the TTL because a Job made with `kubectl create job --from=cronjob/repos-drift` keeps it. The check passes on the manifest because of the annotation, as CronJob `roadmap-incident` does with TTL `3600` (`k8s/devops/cronjob-roadmap-incident.yaml:58`).

## Goals / Non-Goals

**Goals:**
- Delete a finished failed Job of CronJob `repos-drift` one hour after it ends, without a manual step.
- Keep the logs and the failed Job status readable for one hour after the failure.
- Delete the failed Job of `repos-drift` that exists after the release, found at run time by label.

**Non-Goals:**
- Change the rows or the exit status of `devops repos onboard --all --plan`.
- Change the alerts `RepositorySettingsDrift`, `RepositorySettingsUnreadable` and `RepositoryDriftCheckStopped`.
- Fix the cause of the nightly failure, the unreadable rows. Issue #10044 tracks it, and this change does not close it.
- Change the TTL of another CronJob in `k8s/devops/`.

## Decisions

### Set `ttlSecondsAfterFinished` to `3600`

Replace `86400` with `3600` at `k8s/devops/cronjob-repos-drift.yaml:55`. The job runs once each day at 03:41 UTC, so the failed Job of a night stays for the same morning, and it expires long before the next run. The warning `KubeCronJobJobFailed` has a 15-minute threshold (issue #10045), so the one-hour TTL gives the warning time to fire. The kube-state-metrics series of the Job and the logs also stay for one hour.

### Delete the existing failed Job after the release

A change of the CronJob template changes only new Jobs. A Job copies `ttlSecondsAfterFinished` from the template when the CronJob makes it, so a TTL of `3600` in the template does not change a Job that exists. The only Job of `repos-drift` today is `repos-drift-29955101` (Failed, `BackoffLimitExceeded`), with `spec.ttlSecondsAfterFinished` of `86400`, and `KubeCronJobJobFailed` fires on it. The Job that the issue names, `repos-drift-29953661`, no longer exists, because the history limit of 1 deleted it when a later failed Job replaced it. So the follow-up cannot name a Job in advance: a name can be gone before the step runs, and a delete with `--ignore-not-found` of a gone name passes and proves nothing. The earlier premise that the existing failed Job stays failed is removed.

The step finds the Job at run time. It lists the Jobs with `kubectl -n devops get jobs -l app.kubernetes.io/name=repos-drift`, selects each Job with status Failed, and deletes it by name with `kubectl -n devops delete job <name>`, with no `--ignore-not-found`, so a missing Job is an error. Then it asks `devops prometheus query 'ALERTS{alertname="KubeCronJobJobFailed",job_name="<name>"}'`. The branch logic is in the Migration Plan.

## Rejected alternatives

- **Set `failedJobsHistoryLimit` to `0`.** The CronJob controller deletes the failed Job as soon as the next run starts or at once, so the logs of the failure are lost before an operator can read them, and the warning for 15 minutes can stay silent (issue #10045 gives the 15-minute threshold). The issue text also names the history limit as the condition that keeps the alert active.
- **Delete the existing Job only, with no manifest change.** The next failed Job keeps `ttlSecondsAfterFinished: 86400` (`k8s/devops/cronjob-repos-drift.yaml:55`) and fires `KubeCronJobJobFailed` again for most of a day.
- **Remove the TTL field.** Without the field, the Job never expires, and a Job that ends Failed keeps the alert active until a later failed Job replaces it. `docs/guidelines/kubernetes.md:99` asks each Job to set `ttlSecondsAfterFinished`, and the manifest annotation (`k8s/devops/cronjob-repos-drift.yaml:33-35`) keeps the field for a Job made with `kubectl create job --from=cronjob/repos-drift`. The kube-linter check would pass without the field, but the field gives the one-hour limit. So the field stays.
- **Change the command exit status to 0 on a drift row.** The command uses exit 1 as the result of a drift row, and the alert `RepositorySettingsDrift` reads its gauge (`docs/repos/onboard.md:125`). That change is outside this issue.

## Risks / Trade-offs

- **The alert `KubeCronJobJobFailed` still fires for each failed Job, and it recurs each night until #10044 is fixed.** The change makes the warning end after one hour, not stop it, and it does not fix the cause. The Job fails each night at about 03:41 UTC because each row reads `not readable`, so the warning fires for about one hour each night and then ends (it flaps). A real drift also fails the Job by design. → The warning gives one hour to read the logs. The fix of the cause is #10044 (a related item, not closed by this change).
- **The TTL field is an ignore in kube-linter.** The ignore annotation already exists and keeps the field. → The two manifest checks still run and pass on every change.
- **The existing failed Job keeps its TTL of `86400`, and a new nightly failure can replace it before the step runs.** → The Workflow follow-up of `tasks.md` finds the failed Job by label at run time.

## Migration Plan

1. Merge the manifest change and let Argo CD sync `devops` from `k8s/devops`.
2. After the release is deployed, an agent runs `kubectl -n devops get jobs -l app.kubernetes.io/name=repos-drift` and selects each Job with status Failed. Branch A: no Job is Failed. Then the agent runs `devops prometheus query 'ALERTS{alertname="KubeCronJobJobFailed",owner_name="repos-drift"}'`. If the query returns no series, the step ends with the result "nothing to delete". If it returns a series, the step fails, because an alert fires on a Job that the label list does not show.
3. Branch B: a Job is Failed. The agent runs `kubectl -n devops delete job <name>` for it, with no `--ignore-not-found`, and a failure of the delete fails the step. A Job of the next night, which already has the TTL of `3600`, can end by itself in the hour, and the delete is still correct.
4. The agent runs `devops prometheus query 'ALERTS{alertname="KubeCronJobJobFailed",job_name="<name>"}'` for each deleted name and confirms that it returns no series, after the next evaluation of the alert rule.
5. Rollback: set `ttlSecondsAfterFinished` back to `86400`. No data migration is necessary.

## Open Questions

- Which row or rows failed the Job? Answered with the log of `repos-drift-29955101`: no row is off the baseline. The drift lines of all 9 repositories read `not readable` with 0 rows off the baseline (7 unreadable rows each, 5 for `dan-petty/github-workflows`), with the reason `The template at v0.22.0 holds no templates/github-repository.schema.json.` (and the same reason at v0.18.2, v0.19.1 and v0.20.0), and `RepositorySettingsUnreadable` fires for 9 repositories. Issue #10044 covers these unreadable rows: it names the deleted template file and depends on #7497. No drift fix is necessary in this change. #10044 is a related item, and this change does not close it.
