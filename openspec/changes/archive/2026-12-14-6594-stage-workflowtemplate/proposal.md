# Proposal: #6594

## Why
Running stage units as Kubernetes Jobs from a suspended CronJob (`k8s/devops/cronjob-stage.yaml`) required the Service to copy and patch full PodSpecs and forced `ValidatingAdmissionPolicy` `roadmap-service-jobs` to maintain a large set of stage-specific CEL rules. Migrating stage execution to an Argo `WorkflowTemplate` (`k8s/devops/workflowtemplate-stage.yaml`) lets the Service submit a minimal Workflow holding only `workflowTemplateRef` and `arguments` (`roadmap-service-workflows`, #6592), moves per-item mutex and `agent` semaphore coordination into Argo Workflows (ADR 0052), and unblocks #3105.

## What Changes
- Replace `k8s/devops/cronjob-stage.yaml` with `k8s/devops/workflowtemplate-stage.yaml` (`WorkflowTemplate` `roadmap-stage`) running `prepare`, `agent`, and `publish` containers of the runner image with mutex `item-{{workflow.parameters.lock}}-{{workflow.parameters.item}}`, `roadmap-limits` semaphore `agent`, and `retryStrategy` retrying exit code 75 up to 2 times.
- Remove stage CronJob rules from `k8s/devops/roadmap-service/admissionpolicy.yaml` and `k8s/devops/roadmap-service/role.yaml`, and refuse `app.kubernetes.io/component: roadmap-stage` on any Job created by the Service.
- Update `k8s/devops/kustomization.yaml`, `k8s/devops/kustomizeconfig.yaml`, `.trivyignore.yaml`, `ClusterJobs` (`create_workflow` with `dry_run` and `ClusterJobRefusedError`), `stage_submit.py`, `checkout.py`, `job_probe.py`, `phase.py`, `k8s/cluster_job.py`, `commands/k8s/cluster_jobs.py`, and `docs/CLUSTER.md` / `k8s/README.md`.
- Update stage, probe, and k8s tests to exercise `WorkflowTemplate` submission, recovery, dry-run probing, and policy enforcement.

## Capabilities
- `roadmap-stage/job`: Replace CronJob-based stage Job manifests and admission rules with WorkflowTemplate `roadmap-stage` submission and Workflow lifecycle handling.
- `roadmap-service-job-probe`: Probe the `stage` kind via dry-run Workflow creation instead of reading a stage CronJob.

## Impact
- `k8s/devops/workflowtemplate-stage.yaml` (added) and `k8s/devops/cronjob-stage.yaml` (removed)
- `k8s/devops/roadmap-service/admissionpolicy.yaml`, `role.yaml`, `k8s/devops/kustomization.yaml`, `kustomizeconfig.yaml`
- `src/devops_cli/k8s/cluster_job.py`, `cluster_job_api.py`, `src/devops_cli/roadmap/stage/stage_submit.py`, `job_probe.py`, `checkout.py`, `phase.py`
- `docs/CLUSTER.md`, `docs/commands/k8s.md`, `k8s/README.md`

## Feasibility
Confirmed against `k8s/devops/roadmap-service/admissionpolicy.yaml`, `openspec/specs/roadmap-service-workflows/spec.md` (#6592), `argo-lint`, `kubeconform`, `kube-linter`, `mypy --strict`, `devops docs check`, and 234 targeted tests.

## Existing Tool Considered
Argo Workflows (`argoproj/argo-workflows`, Apache-2.0) is already deployed in the cluster and provides `WorkflowTemplate`, `synchronization.mutexes`, `synchronization.semaphores`, `retryStrategy`, `ttlStrategy`, and `podGC`. This change adopts the existing cluster tool instead of maintaining bespoke CronJob pod-patching and CEL admission rules.
