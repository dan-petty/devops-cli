# Proposal: #10160

## Why
Every `roadmap-implement` Workflow pod (`devops-cli-implement-devops-cli-9535`, `9602`, `9743`, `homelab-1286`) stalled in `Init:0/1` until deadline (`ci_infra` consecutive failures, #10160) with kubelet event:

`MountVolume.SetUp failed for volume "config" : configmap "devops-cli-overrides" not found`

`k8s/devops/workflowtemplate-roadmap-implement.yaml:102` referenced `devops-cli-overrides` instead of `devops-cli-config-overrides`, which every other WorkflowTemplate and CronJob in `k8s/devops/` mounts.

## What Changes
- Change the projected `config` volume source in `k8s/devops/workflowtemplate-roadmap-implement.yaml` from `devops-cli-overrides` to `devops-cli-config-overrides`.
- Assert the projected `config` volume ConfigMap names (`devops-cli-config` and `devops-cli-config-overrides`) in `test_workflowtemplate_roadmap_implement_manifest_contract` (`tests/k8s/test_k8s_cluster_job.py`).

## Capabilities

### Modified Capabilities
- `roadmap-implement-job/runner-job`: Require `WorkflowTemplate` `roadmap-implement` to project `devops-cli-config` and `devops-cli-config-overrides` into its `config` volume.

## Impact
- Unblocks all `roadmap-implement` Argo Workflow pods across managed repositories.
- Prevents regression via the manifest contract test in `tests/k8s/test_k8s_cluster_job.py`.

## Feasibility
Confirmed against the live cluster (`kubectl -n devops get configmaps` lists `devops-cli-config-overrides`; `kubectl -n devops describe pod devops-cli-implement-devops-cli-9602-34923c-prepare-372263129` shows `configmap "devops-cli-overrides" not found` x158 over 5h7m).

## Existing Tool Considered
No external tool applies; this is a one-line manifest typo fix and contract test assertion (cost: ~5 minutes, zero new dependencies).
