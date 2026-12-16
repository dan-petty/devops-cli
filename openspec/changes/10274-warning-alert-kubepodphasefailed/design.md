# Design

## Context

See `proposal.md` (Why). WorkflowTemplate `project-review` currently sets `podGC.strategy: OnWorkflowSuccess` and `ttlStrategy.secondsAfterCompletion: 3600` (`k8s/devops/workflowtemplate-project-review.yaml:31-34`). Argo Workflows v4.1.7 deletes the pods of a failed Workflow only when the Workflow completes, so the failed pod of a failed run stays in the phase Failed until the 1 h TTL removes the Workflow and its pods.

## Goals / Non-Goals

**Goals:**

- Delete each completed pod of WorkflowTemplate `project-review` as soon as it completes, so a failed pod does not stay in the phase Failed for 15 minutes.
- Keep the Workflow and its failure status for the 1 h `ttlStrategy`, and keep `ArgoWorkflowFailed` as the warning of a failed run.
- Keep the manifest valid for `kubeconform`, `kube-linter` and `argo-lint`, and keep the fields that admission policy `workflowtemplate-required-fields` requires.

**Non-Goals:**

- Change the alert rule `KubePodPhaseFailed` or any rule of the cluster. Those rules live in dan-petty/homelab (`k8s/README.md:312`).
- Change the schedule, the deadline, the TTL, the image, the network policy or the other WorkflowTemplates.
- Keep the container log of a failed pod in the cluster after it completes. The Workflow alert reads logs in Loki (`k8s/README.md` Alerting, `ArgoWorkflowFailed` row).

## Decisions

### D1: Set `spec.podGC.strategy` to `OnPodCompletion`

In `k8s/devops/workflowtemplate-project-review.yaml:34`, set `strategy: OnPodCompletion`. The rest of the WorkflowTemplate stays as it is, including `ttlStrategy.secondsAfterCompletion: 3600` (`:31-32`).

Proof:

- Argo Workflows v4.1.7 defines `PodGCOnPodCompletion` as a valid `PodGCStrategy` (`pkg/apis/workflow/v1alpha1/workflow_types.go:134-157`).
- `determinePodCleanupAction` in `workflow/controller/pod/cleanup.go:50-53` returns `deletePod` for `PodGCOnPodCompletion`. For `PodGCOnWorkflowSuccess`, it returns `deletePod` only when `workflowPhase == wfv1.WorkflowSucceeded`. `workflow/controller/pod_cleanup.go:43-47` calls the cleanup only for a pod whose node phase is fulfilled.
- Admission policy `workflowtemplate-required-fields` checks only that `spec.podGC.strategy` exists (`k8s/devops/admissionpolicy-workflowtemplate.yaml:23-24`).
- `argo lint --offline` on a temporary copy of the template with `OnPodCompletion` exited 0 with `no linting errors found!` (argo v4.1.7).

The failed Workflow remains in the cluster for the TTL and `ArgoWorkflowFailed` reads Workflow metrics, not the pod. So a failed run still warns.

## Risks / Trade-offs

- **A failed pod log is not kept by the pod TTL.** With `OnPodCompletion`, Argo deletes the pod when its main container ends, so `kubectl logs` on the failed pod does not work after the deletion. The log still reaches Loki, which the runbook of `ArgoWorkflowFailed` names (`k8s/README.md`, Alerting table). The failed Workflow object and its status stay for the 1 h `ttlStrategy`.
- **A retry strategy or a second pod in the Workflow.** The template has no `retryStrategy` on the entrypoint (`k8s/devops/workflowtemplate-project-review.yaml:48-55`), so each step pod is deleted only after it completes. `due-review` has `retryStrategy` for exit 75 (`:67-69`); its completed failed attempt pod is deleted before the retry pod starts, and Argo keeps the retry status in the Workflow.

## Rejected alternatives

- **Exclude Argo Workflow pods from `KubePodPhaseFailed`.** The rule and its runbook live in dan-petty/homelab, and this repository holds no environment tree (`k8s/README.md:312`). The rule description expects manual cleanup of an Argo Workflow pod after reading it (issue body). A change of another repository cannot remove the alert from this checkout.
- **Shorten `ttlStrategy.secondsAfterCompletion`.** The current value is 3600 s (`k8s/devops/workflowtemplate-project-review.yaml:31-32`). A TTL below 15 minutes stops the alert but removes the failed Workflow and its logs too soon for a person to read them. A TTL above 15 minutes still lets the pod reach the 15-minute alert.
- **Keep `OnWorkflowSuccess` and delete the failed pod by hand.** The failed pod comes back on the next failed run; archived change `openspec/changes/archive/2026-12-16-10172-clear-the-failed-project-review-pod/design.md` records that a manual deletion clears the alert for less than one hour.

## Open Questions

None.
