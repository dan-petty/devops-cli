# Proposal

## Why

The warning alert `KubePodPhaseFailed` stays active for 15 minutes for a failed pod of Workflow `project-review` in namespace `devops` (#10274). WorkflowTemplate `project-review` sets `podGC.strategy: OnWorkflowSuccess`, so a failed Workflow keeps its Failed pod until `ttlStrategy.secondsAfterCompletion: 3600` removes it (`k8s/devops/workflowtemplate-project-review.yaml:31-34`). The pod has no Job owner, so the cluster alert reports it, while `ArgoWorkflowFailed` already reports the failed Workflow.

## What Changes

- Set `spec.podGC.strategy` of WorkflowTemplate `project-review` in `k8s/devops/workflowtemplate-project-review.yaml` to `OnPodCompletion`. Argo deletes each completed pod, so a failed pod does not stay in the phase Failed for 15 minutes. The failed Workflow still warns through `ArgoWorkflowFailed`.
- Update the `roadmap-project-review-schedule` requirement "Project review WorkflowTemplate and CronWorkflow" to name `podGC.strategy: OnPodCompletion` and add the post-release live read of the WorkflowTemplate.
- The change alters a manifest, which a consumer observes, so it carries a spec delta.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review-schedule`: the requirement of WorkflowTemplate `project-review` names `podGC.strategy: OnPodCompletion` and proves it with the live read of the WorkflowTemplate.

## Impact

- Changed manifest: `k8s/devops/workflowtemplate-project-review.yaml`.
- No source code, dependency, Secret, NetworkPolicy, alert rule, schedule, image or hand-written document changes.
- The failed Workflow and its status remain for the 1 h `ttlStrategy`. Only its pod is deleted on completion.
- After the release, a failed `project-review` pod no longer triggers `KubePodPhaseFailed` for 15 minutes.

## Feasibility

- The premise is confirmed in the repository. `k8s/devops/workflowtemplate-project-review.yaml:31-34` sets `ttlStrategy.secondsAfterCompletion: 3600` and `podGC.strategy: OnWorkflowSuccess`, and `k8s/README.md:181` states that a failed Workflow keeps its pods until its `ttlStrategy` (1 hour) removes them. The issue pod name `project-review-1797394020-due-review-4082673627` matches the `due-review` template of the WorkflowTemplate (`k8s/devops/workflowtemplate-project-review.yaml:48-75`).
- The admission policy permits the new value. `k8s/devops/admissionpolicy-workflowtemplate.yaml:23-24` requires `spec.podGC.strategy` to be set and names no fixed value.
- Argo Workflows v4.1.7 reads `OnPodCompletion` as a valid strategy (`pkg/apis/workflow/v1alpha1/workflow_types.go:134-157`). In `workflow/controller/pod/cleanup.go:50-53`, `OnWorkflowSuccess` returns `deletePod` only when `workflowPhase == wfv1.WorkflowSucceeded`, and `OnPodCompletion` returns `deletePod`. `workflow/controller/pod_cleanup.go:43-47` calls the cleanup for each pod whose node phase is fulfilled. So a failed pod is deleted when it completes.
- `argo lint --offline` on a temporary copy of `workflowtemplate-project-review.yaml` with `OnPodCompletion` exited 0 with `no linting errors found!` (argo v4.1.7).
- The pod phase, the alert firing and the live WorkflowTemplate are issue data. This checkout holds no cluster alert rule; the rules of the cluster are in `k8s/README.md` of dan-petty/homelab (Alerting), as `k8s/README.md:312` states.
- Tool versions used for this plan: `openspec 2.4.1`, `argo v4.1.7`, `kubectl v1.37.4`, `kubeconform v0.8.0`.

## Existing Tool Considered

The alternatives check of 2026-12-16 in the issue body has the verdict `none`. No open, maintained tool or library covers this alert. The need is local cluster configuration: Argo Workflows `podGC` is the built-in feature that removes completed pods, so the change adds no code and no dependency. Internal code deleted: none.
