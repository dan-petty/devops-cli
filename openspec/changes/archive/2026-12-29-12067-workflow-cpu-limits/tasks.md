# Tasks

## 1. Raise throttled workflow and CronJob CPU limits

- [x] 1.1 Raise `limits.cpu` on `publish` (`"4"`), `prepare` (`"4"`), `clone` (`"2"`), and `roadmap-incident` (`"2"`) across `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/runner-sizes/base/cronjob-runner.yaml`, `k8s/devops/workflowtemplate-roadmap-resolve.yaml`, `k8s/devops/cronjob-research-sweep.yaml`, and `k8s/devops/cronjob-roadmap-incident.yaml`.
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`

## 2. Archive the change

- [x] 2.1 Archive the change in the last commit of the pull request.
  - Verification: `$ openspec validate --all --strict`

## Workflow follow-up

- Pending an agent: 24 hours after the release rolls out to the cluster, verify CFS throttling for `publish`, `prepare`, `clone`, and `roadmap-incident` in namespace `devops` drops below 25 % and post the result in 1 comment on #12067.
- Pending a person: merge the pull request after required CI checks pass.
