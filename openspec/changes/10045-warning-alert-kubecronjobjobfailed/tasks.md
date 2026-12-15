# Tasks

## 1. Set the Job TTL of CronJob `repos-drift` to one hour

Kind: other. Reads: `k8s/devops/cronjob-repos-drift.yaml`, `docs/guidelines/kubernetes.md`, `k8s/devops/cronjob-roadmap-incident.yaml`. Changes: `k8s/devops/cronjob-repos-drift.yaml`.

- [ ] 1.1 Set `spec.jobTemplate.spec.ttlSecondsAfterFinished` to `3600` in `k8s/devops/cronjob-repos-drift.yaml`, in place of `86400`. Keep `failedJobsHistoryLimit` unset. Add one comment line at the top of the manifest that says a finished Job stays for one hour so the warning `KubeCronJobJobFailed` has time to fire (#10045).
  - Verification: `$ uv run devops kustomize build k8s/devops` includes CronJob `repos-drift` with `spec.jobTemplate.spec.ttlSecondsAfterFinished` equal to `3600`
- [ ] 1.2 Run the schema check and the lint check of the product base.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## Workflow follow-up

- Pending an agent: after the release with the change is deployed (earliest start), and no later than 7 days after the release (latest start), run `kubectl -n devops delete job repos-drift-29953661 --ignore-not-found=true`, then run `kubectl -n devops get job repos-drift-29953661` and confirm that the alert `KubeCronJobJobFailed` for `repos-drift` is not active. Post in one comment on #10045 that the get command returns `NotFound` and that the alert is not active.
