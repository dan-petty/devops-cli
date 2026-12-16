# Tasks

## 1. Set the Job TTL of CronJob `openrouter-reconcile` to one hour

Kind: other. Reads: `k8s/devops/cronjob-openrouter-reconcile.yaml`, `k8s/devops/cronjob-repos-drift.yaml`, `docs/guidelines/kubernetes.md`. Changes: `k8s/devops/cronjob-openrouter-reconcile.yaml`.

- [ ] 1.1 Set `spec.jobTemplate.spec.ttlSecondsAfterFinished` to `3600` in `k8s/devops/cronjob-openrouter-reconcile.yaml`, in place of `86400`. Keep `failedJobsHistoryLimit` unset. Add one comment line next to the field (at line 36) that says a finished Job stays for one hour so the warning `KubeCronJobJobFailed` has time to fire (#10254).
  - Verification: `$ uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "openrouter-reconcile") | select(.spec.jobTemplate.spec.ttlSecondsAfterFinished == 3600)'` prints the CronJob and exits 0. It exits 1 on the manifest before the change (the value is `86400`).
- [ ] 1.2 Check that `failedJobsHistoryLimit` stays unset in the rendered CronJob.
  - Verification: `$ uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "openrouter-reconcile") | select(.spec | has("failedJobsHistoryLimit") | not)'` prints the CronJob and exits 0. It also exits 0 before the change, so it is a regression guard.
- [ ] 1.3 Run the schema check and the lint check of the product base. Both also pass before the change, so they are regression guards and do not prove the TTL change (task 1.1 proves it).
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## Workflow follow-up

- Pending an agent: after the release with the change is deployed (earliest start) and no later than 7 days after the release (latest start), delete each failed Job of CronJob `openrouter-reconcile` and confirm that the warning alert clears. The step names no Job in advance, because a later failed Job can replace the Job named by the issue, and a Job that exists before the release keeps its TTL of `86400`. The steps are:
  1. Run `kubectl -n devops get jobs -l app.kubernetes.io/name=openrouter-reconcile` and select each Job with status Failed.
  2. If no Job is Failed, run `devops prometheus query 'ALERTS{alertname="KubeCronJobJobFailed",owner_name="openrouter-reconcile"}'`. If it returns no series, post that no Job had status Failed and stop. If it returns a series, the step fails: an alert fires on a Job that the label list does not show.
  3. If a Job is Failed, run `kubectl -n devops delete job <name>` for it. Do not use `--ignore-not-found`. A failure of the delete fails the step.
  4. After the next evaluation of the alert rule, run `devops prometheus query 'ALERTS{alertname="KubeCronJobJobFailed",owner_name="openrouter-reconcile"}'`. It must return no series.
  5. Post one comment on #10254 that names each deleted Job, or says that no Job had status Failed, and gives the query result.
- The cause of the failed reconciliation Job is separate. #10043 records it, and this change does not close it.
