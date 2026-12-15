# Tasks

## 1. Set the Job TTL of CronJob `repos-drift` to one hour

Kind: other. Reads: `k8s/devops/cronjob-repos-drift.yaml`, `docs/guidelines/kubernetes.md`, `k8s/devops/cronjob-roadmap-incident.yaml`. Changes: `k8s/devops/cronjob-repos-drift.yaml`.

- [ ] 1.1 Set `spec.jobTemplate.spec.ttlSecondsAfterFinished` to `3600` in `k8s/devops/cronjob-repos-drift.yaml`, in place of `86400`. Keep `failedJobsHistoryLimit` unset. Add one comment line next to the field (at line 55, under the comment at lines 52-53) that says a finished Job stays for one hour so the warning `KubeCronJobJobFailed` has time to fire (#10045).
  - Verification: `$ uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "repos-drift") | select(.spec.jobTemplate.spec.ttlSecondsAfterFinished == 3600) | .metadata.name'` prints `repos-drift` and exits 0. It exits 1 on the manifest before the change (the value is `86400`).
- [ ] 1.2 Check that `failedJobsHistoryLimit` stays unset in the rendered CronJob.
  - Verification: `$ uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "repos-drift") | select(.spec | has("failedJobsHistoryLimit") | not) | .metadata.name'` prints `repos-drift` and exits 0. It also exits 0 before the change, so it is a regression guard.
- [ ] 1.3 Run the schema check and the lint check of the product base. Both also pass before the change, so they are regression guards and do not prove the TTL change (task 1.1 proves it).
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## Workflow follow-up

- Pending an agent: after the release with the change is deployed (earliest start), and no later than 7 days after the release (latest start), delete the failed Job of CronJob `repos-drift` and check the alert. The step names no Job in advance, because the Job `repos-drift-29953661` of the issue no longer exists (the CronJob keeps one failed Job, and `repos-drift-29955101` replaced it), and a TTL of `3600` in the template does not change an existing Job (the existing Job keeps its TTL of `86400`). The earlier premise that the existing failed Job stays failed is removed. The steps are:
  1. Run `kubectl -n devops get jobs -l app.kubernetes.io/name=repos-drift` and select each Job with status Failed.
  2. If no Job is Failed, run `devops prometheus query 'ALERTS{alertname="KubeCronJobJobFailed",owner_name="repos-drift"}'`. If it returns no series, post "nothing to delete" and stop. If it returns a series, the step fails: an alert fires on a Job that the label list does not show.
  3. If a Job is Failed, run `kubectl -n devops delete job <name>` for it. Do not use `--ignore-not-found`. A failure of the delete fails the step.
  4. After the next evaluation of the alert rule, run `devops prometheus query 'ALERTS{alertname="KubeCronJobJobFailed",job_name="<name>"}'` for each deleted name. It must return no series.
  5. Post in one comment on #10045 the names of the deleted Jobs and the result of the query. Say that the alert recurs each night, for about one hour, until #10044 is fixed.
