# Proposal

## Why

Warning alert `KubePodNotReady` reported the pod `devops/devops-cli-implement-devops-cli-10868-ddafe1-agent-380217285` as not ready, and the alert had been active for 18 minutes (issue #10926, open, still firing when this plan started). The live rule fires after 15 minutes of that state, so the pod had not been ready for more than 30 minutes. The pod is the `agent` step pod of the implement Workflow of item 10868: `RepoRef.unit_name` names an implement unit `devops-cli-implement-<slug>-<item>-<hash>` (`src/devops_cli/github/repo_ref.py:182-188`), and Argo names a step pod `<workflow>-<step>-<node id>`.

Cause: the Service ends a managed implement Workflow only when a pod of it has been `Unschedulable` for more than 600 seconds (`src/devops_cli/roadmap/implement/implement_deadline.py:202-207`, `src/devops_cli/config/constants.py:4501`) or when the Workflow log has been silent for `roadmap.implement.deadline_stall_seconds`, 4200 seconds (`src/devops_cli/config/defaults.py:1117`). A step pod that is not ready for any other reason — a `Pending` pod that the scheduler placed, a pod whose `gateway-proxy` sidecar never passes its startup probe, or a `Running` pod with a container that is not ready — is left in place to the stall time, so it stays not ready for up to 70 minutes. `KubePodNotReady` counts a pod that is `Pending`, `Unknown`, or `Running` with `kube_pod_status_ready{condition="true"} == 0` for 15 minutes (`openspec/changes/archive/2026-12-16-10284-warning-alert-kubepodnotready/design.md:44`, issue #10284 closed as completed), and guideline T5 sets 15 minutes as the limit (`docs/guidelines/kubernetes.md:33`).

The alert keeps its 15-minute window: T5 sets it, and the rule is in the homelab environment tree, not in this repository.

The refine section of the issue proposes another change, `prepare` as a native sidecar in `k8s/devops/workflowtemplate-stage.yaml`. The repository shows that change cannot be the cause of this alert. In `roadmap-implement` each phase is its own step pod (`k8s/devops/workflowtemplate-roadmap-implement.yaml:116-124`, `docs/CLUSTER.md:93`), no template of it runs `prepare` as an init container, and a running implement pod reads `3/3` ready. The `prepare` init container, and the 1 of 324 pods whose `prepare` went above 15 minutes with a maximum of 18 minutes, belong to `roadmap-stage` (`k8s/devops/workflowtemplate-stage.yaml:139-147`, `docs/CLUSTER.md:106`), whose pods are named `devops-cli-stage-...`. That case stays as it is; this change does not fix it.

## What Changes

- The Service reads the pod conditions `PodScheduled`, `Initialized` and `Ready` of the pods of a managed implement Workflow, and ends the Workflow with `spec.shutdown: Terminate` when one of them has not been in a ready state for more than 420 seconds, counted from the earliest `lastTransitionTime` of the three whose status is not `True`. A pod in phase `Succeeded` or `Failed` is not counted.
- The mark keeps the existing `roadmap.devops-cli/stalled` annotation and adds `roadmap.devops-cli/unschedulable` when the pod has `PodScheduled=False` with the reason `Unschedulable`, else `roadmap.devops-cli/not-ready`.
- `CONST_ROADMAP_IMPLEMENT_NOT_READY_SECONDS` (420) replaces `CONST_ROADMAP_IMPLEMENT_UNSCHEDULABLE_SECONDS` (600): the implement row counts the unit that it is waiting for in its queue (`src/devops_cli/roadmap/run.py:978`), so the row runs every 7 minutes while a unit runs (`k8s/devops/configmap.yaml:337-341`, `src/devops_cli/config/settings.py:1568-1574`), and the Workflow ends at most 14 minutes after its pod became not ready, inside the 15 minutes of T5. At 600 seconds the last round could be at 17 minutes.
- `JobPodSnapshot` names the time the pod stopped being ready and the containers of it that are not ready with the reason of each waiting state; the Service writes that list into the value of `roadmap.devops-cli/not-ready`. The report of a Workflow that ended for such a pod records the class `ci_infra` (action `retry`) instead of `timeout`, and its comment names that list, so the next occurrence names its own trigger.
- The documents that state the rule (`docs/CLUSTER.md:93`, `docs/ROADMAP_WORKFLOW.md:275`, `docs/ROADMAP_WORKFLOW.md:289`) state the not-ready limit, the new annotation and the class.

## Capabilities

Modified: `roadmap-implement-job/deadline`. Added: `roadmap-implement-job/record`.

## Impact

- `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/implement/implement_deadline.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/lang/en/messages.py`.
- A run whose pod stays not ready now ends within 14 minutes instead of 70, and the item records the class `ci_infra`, so a new attempt follows as it does for a stall (`openspec/specs/roadmap-implement-job/deadline/spec.md:109-135`).
- Two tests of the old 600-second rule change their name and their numbers, and one of them is replaced.

## Feasibility

**Premise verdict:** holds

The alert is live and the repository holds the gap that keeps its pod not ready: the Service leaves a step pod that is not ready until the 4200-second stall time, 4.6 times the 15 minutes of T5. The plan changes that gap and names no work it cannot prove: which non-ready state the pod of #10926 was in is not in this checkout, so the report names it on the next occurrence instead.

## Existing Tool Considered

The alternatives check in the issue body found no tool for an alert ticket and named Kubernetes monitoring, which alerts on a not-ready pod but does not end or ready it. The repository already uses the two mechanisms this change uses: the Service reads the pods of a Workflow to end it (`src/devops_cli/roadmap/implement/implement_deadline.py:183-207`) and the report already carries a failure class and a container reason (`src/devops_cli/roadmap/implement/implement_submit.py:305-340`). No new dependency.

## Dependencies

None.
