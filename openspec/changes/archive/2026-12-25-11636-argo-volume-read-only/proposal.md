# Proposal: #11636

## Why
Argo mounts its volume `/var/run/argo` with write access in each init container that a template declares. The phases of the roadmap units need no write access to the Argo volume (#11636). #10265 mounts it read only for `roadmap-refine`, and `roadmap-alternatives` and `roadmap-resolve` have the same shape. dan-petty/homelab#2338 changes the Argo controller to the init-less pod layout for `roadmap-stage`. There one container `supervisor` replaces `init` and `wait`, and the code names only these two.

## What Changes
- `k8s/devops/workflowtemplate-roadmap-alternatives.yaml` and `k8s/devops/workflowtemplate-roadmap-resolve.yaml`: a `podSpecPatch` mounts the Argo volume read only in `prepare` and `agent`.
- `src/devops_cli/k8s/cluster_job_api.py`: `_ARGO_CONTAINERS` holds `supervisor` too.
- `src/devops_cli/roadmap/project_review/catalog.yaml`: the two runner facts read `supervisor` too.
- `docs/CLUSTER.md`: the ready count of a pod names the container of each layout.

The change fits one pull request.

## Capabilities
- `argo-workflow-templates`: an init container beside a model phase has the Argo volume read only.
- `ai-gateway-loopback-proxy`: the log and the end of a unit leave out the containers of Argo in both layouts.
- `roadmap-project-review/facts`: the runner facts read the container `supervisor`.

## Impact
The live pods change at the release: one mount of each init container gets `readOnly: true`. No phase writes to `/var/run/argo`. The code reads pods of both layouts, so the order of the release and of the change in `dan-petty/homelab` is free for running units, and the release goes first.

## Feasibility
Argo v4.1.8 adds the mount to the init containers of the template and then applies `podSpecPatch` (`workflow/controller/workflowpod.go`). Its pod builder, run on the manifests of this change in both layouts, gives `readOnly: true` for `/var/run/argo` in each init container of the template and write access in the containers of Argo and in `main`, which the executor needs.

## Existing Tool Considered
`podSpecPatch` is a field of Argo Workflows. The change adds no code but one name in a set.
