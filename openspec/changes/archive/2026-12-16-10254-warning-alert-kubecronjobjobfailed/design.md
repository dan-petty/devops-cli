# Design

## Context

See `proposal.md` - Why. CronJob `openrouter-reconcile` runs `devops ai spend reconcile-openrouter` once each day at 01:17 UTC (`k8s/devops/cronjob-openrouter-reconcile.yaml:24`, args at `:59-62`). `backoffLimit: 0` at `:35` makes the Job Failed after one attempt when the command exits 1. `ttlSecondsAfterFinished` is `86400` at `:36`. The CronJob sets no history limit in `:23-38`, so the default `failedJobsHistoryLimit` of 1 applies. The annotation `ignore-check.kube-linter.io/job-ttl-seconds-after-finished` at `:16-19` permits the TTL field, as it does for CronJob `repos-drift` (`k8s/devops/cronjob-repos-drift.yaml:33-35`). `docs/guidelines/kubernetes.md:99` asks each Job to set `activeDeadlineSeconds`, `backoffLimit` and `ttlSecondsAfterFinished`.

The issue reports Job `openrouter-reconcile-29956397` in status Failed, and `KubeCronJobJobFailed` active for 157 minutes. The Job failed in the reconciliation, and #10273 records the cause. The planning environment has no cluster connection, so this plan does not re-read the live Job or the live alert.

## Goals / Non-Goals

**Goals:**
- Delete a finished failed Job of CronJob `openrouter-reconcile` one hour after it ends, with no manual step.
- Keep the logs and the failed Job status readable for one hour after the failure.
- Delete each failed Job of `openrouter-reconcile` that exists after the release, found at run time by label.

**Non-Goals:**
- Change the reconciliation, its exit status or the cause of the failed Job. #10273 records the cause.
- Change the alert rules `KubeCronJobJobFailed` or `OpenRouterReconcileJobFailed`.
- Change the TTL or the history limit of another CronJob in `k8s/devops/`.

## Decisions

### Set `ttlSecondsAfterFinished` to `3600`

Replace `86400` with `3600` at `k8s/devops/cronjob-openrouter-reconcile.yaml:36`, and add one comment line next to the field that names the one-hour lifetime of a finished Job. The Job runs once each day at 01:17 UTC (`k8s/devops/cronjob-openrouter-reconcile.yaml:24`), so the failed Job of a run stays for the same hour and expires long before the next run. The issue gives the warning threshold of 15 minutes, so the one-hour TTL gives the warning time to fire. The kube-state-metrics series of the Job and the logs also stay for one hour. The value matches the fix of CronJob `repos-drift` for the same warning (`k8s/devops/cronjob-repos-drift.yaml:55-56`). The manifest annotation at `k8s/devops/cronjob-openrouter-reconcile.yaml:16-19` already permits the TTL field.

### Keep `failedJobsHistoryLimit` unset

The CronJob sets no history limit at `k8s/devops/cronjob-openrouter-reconcile.yaml:23-38`, so the default of one failed Job applies. The TTL controller deletes a failed Job one hour after it ends. A later failed Job replaces it before that only when the next run fails, because the schedule is daily at 01:17 UTC. The default history limit keeps the log of the failure readable for the one hour that the TTL gives.

### Delete the failed Jobs that exist after the release by label

A change of the CronJob template changes only new Jobs. A Job gets `ttlSecondsAfterFinished` from the template when the CronJob makes the Job, so a Job that exists before the release keeps `86400`. The issue names Job `openrouter-reconcile-29956397`, and a later failed Job can replace it (default history limit 1). A delete by name can then hit a missing Job, and a delete with `--ignore-not-found` of a missing name passes and proves nothing. The post-release step therefore lists the Jobs at run time with `kubectl -n devops get jobs -l app.kubernetes.io/name=openrouter-reconcile` (the label is at `k8s/devops/cronjob-openrouter-reconcile.yaml:31`), selects each Job with status Failed, and deletes it by name with `kubectl -n devops delete job <name>`, with no `--ignore-not-found`.

The step then runs `devops prometheus query 'ALERTS{alertname="KubeCronJobJobFailed",owner_name="openrouter-reconcile"}'` after the next evaluation of the alert rule. The command is at `src/devops_cli/commands/prometheus.py:118` and in `docs/commands/prometheus.md:9`. The branch logic is in the Migration Plan.

## Rejected alternatives

- **Delete the existing failed Job by hand only, with no manifest change.** The next failed Job keeps `ttlSecondsAfterFinished: 86400` (`k8s/devops/cronjob-openrouter-reconcile.yaml:36`) and keeps the warning active for most of a day.
- **Set `failedJobsHistoryLimit` to `0`.** The CronJob controller can delete the failed Job before the 15-minute warning threshold, and the log of the failure disappears before an operator can read it. The issue gives the 15-minute threshold.
- **Delete a named Job only (`openrouter-reconcile-29956397`).** The CronJob runs daily (`k8s/devops/cronjob-openrouter-reconcile.yaml:24`), keeps one failed Job by default (`:23-38`), and can replace the failed Job before the step runs. A missing name makes the result of the delete unclear.
- **Wait for the TTL of the existing failed Job to expire.** The Job that exists before the release keeps `86400` (`k8s/devops/cronjob-openrouter-reconcile.yaml:36`), so the warning can stay active for up to 24 hours after the release.
- **Change the alert rule.** The alert rule is in dan-petty/homelab, not in this tree. The failed Job still stays in the namespace for `86400` (`k8s/devops/cronjob-openrouter-reconcile.yaml:36`), so a rule change hides the symptom and leaves the failed Job.
- **Remove the `ttlSecondsAfterFinished` field.** Without the field, a failed Job never expires. `docs/guidelines/kubernetes.md:99` asks each Job to set `ttlSecondsAfterFinished`, and the annotation at `k8s/devops/cronjob-openrouter-reconcile.yaml:16-19` keeps the field for a Job made with `kubectl create job --from=cronjob/openrouter-reconcile`. So the field stays.

## Risks / Trade-offs

- **The warning still fires when a reconciliation Job fails, and it recurs on each failed run until the cause in #10273 is fixed.** The change makes the warning end after one hour in place of 24 hours, and it does not fix the cause. → The warning gives one hour to read the logs. #10273 tracks the cause and is not closed by this change.
- **The failed Job that exists before the release keeps its TTL of `86400`.** → The Workflow follow-up finds each failed Job by label at run time and deletes it after the release.
- **The TTL field is an ignore in kube-linter.** The ignore annotation already exists at `k8s/devops/cronjob-openrouter-reconcile.yaml:16-19` and keeps the field. → The two manifest checks still run and pass on every change.

## Migration Plan

1. Merge the manifest change. The release that contains it, and the deploy of the product base, apply the new CronJob template. New Jobs get `ttlSecondsAfterFinished: 3600`.
2. After the release is deployed (earliest start) and no later than 7 days after the release (latest start), an agent runs `kubectl -n devops get jobs -l app.kubernetes.io/name=openrouter-reconcile` and selects each Job with status Failed.
3. Branch A: no Job is Failed. The agent runs `devops prometheus query 'ALERTS{alertname="KubeCronJobJobFailed",owner_name="openrouter-reconcile"}'`. If the query returns no series, the step ends with the result "nothing to delete". If it returns a series, the step fails, because an alert fires on a Job that the label list does not show.
4. Branch B: a Job is Failed. The agent runs `kubectl -n devops delete job <name>` for each such Job, with no `--ignore-not-found`, and a failure of the delete fails the step. A Job of the next run, which already has the TTL of `3600`, can end by itself in the hour, and the delete is still correct.
5. After the next evaluation of the alert rule, the agent runs `devops prometheus query 'ALERTS{alertname="KubeCronJobJobFailed",owner_name="openrouter-reconcile"}'`. It must return no series.
6. The agent posts one comment on #10254 that names each deleted Job, or says that no Job had status Failed, and gives the query result.
7. Rollback: set `ttlSecondsAfterFinished` back to `86400`. No data migration is necessary.

## Open Questions

- Which Jobs have status Failed when the post-release step runs? The step lists them by label at run time and names none in advance. The answer does not change the manifest or the commands.
