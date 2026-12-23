# Proposal: #11185

## Why
The roadmap Service starts no docs audit, no infra plan, no conflict fix and no review Job (#11185). Its Role does not permit a read of three of the four runner CronJobs, so the API server gives 403 and the webhook gets HTTP 500. A second defect is behind the first one: in these three CronJobs the init container `agent` comes before `prepare`, so the code does not see the phases and builds no Job. Both came with #11031.

## What Changes
- Role `roadmap-service-jobs` permits `get` on the four runner CronJobs and on `devops-cli-scan-run`, each by name.
- The three patches in `k8s/devops/runner-sizes/` name `prepare` before `agent`. The rendered containers keep the same content.
- `docs/CLUSTER.md` names the CronJobs of the Role.

## Capabilities
- Changed: `roadmap-implement-runner`, the Role of the Service.
- Changed: `runner-job-sizes`, the order of the phases in each template.

## Impact
The Service starts the four kinds of Job again. No verb is new, and a CronJob holds only names of Secrets, no secret value. The change fits one pull request.

## Feasibility
- `kubectl auth can-i get cronjobs.batch/devops-cli-runner-docs-audit -n devops --as=system:serviceaccount:devops:roadmap-service` prints `no` before the change.
- `kubectl kustomize k8s/devops/runner-sizes/docs-audit` gives `agent`, then `prepare`, before the change. `template_cpu` then raises `has no container runner`.
- After the change, the API server admits a server dry run of the Job of `runner_job` for each of the three templates, as the account of the Service.

## Existing Tool Considered
Kubernetes RBAC and kustomize do the work. The change adds no code.
