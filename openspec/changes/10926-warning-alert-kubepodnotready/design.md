# Design

## Context

See proposal.md — Why. The constraints that shape the approach:

- An implement Workflow runs its three phases as three ordered step pods: `kubectl kustomize k8s/devops | yq 'select(.kind == "WorkflowTemplate" and .metadata.name == "roadmap-implement") | .spec.templates[0].steps | length'` prints `3` (`k8s/devops/workflowtemplate-roadmap-implement.yaml:116-124`). One of the three step templates has a native sidecar: `kubectl kustomize k8s/devops | yq -r 'select(.kind == "WorkflowTemplate") | .metadata.name + "\t" + ([.spec.templates[] | select((.initContainers // []) | any_c(.restartPolicy == "Always")) | .name] | join(","))' | grep -v '	$'` prints `roadmap-implement agent` and `roadmap-stage stage`. `docs/CLUSTER.md:93` records that a running implement pod reads `3/3` ready.
- The live `KubePodNotReady` rule counts a pod in phase `Pending` or `Unknown`, and a pod in phase `Running` with `kube_pod_status_ready{condition="true"} == 0`, for 15 minutes (`openspec/changes/archive/2026-12-16-10284-warning-alert-kubepodnotready/design.md:44`).
- The Service already reads the pods of a managed Workflow in each round, for the `Unschedulable` guard (`src/devops_cli/roadmap/implement/implement_deadline.py:183-207`), and the pod read already carries the conditions (`src/devops_cli/k8s/cluster_job_api.py:199-209`).
- The implement row runs every 7 minutes while a unit runs: its queue includes the unit it is waiting for (`src/devops_cli/roadmap/run.py:978`), and the row with `backlog_threshold: 1` uses `backlog_interval_minutes: 7` when the queue it counted is at the threshold or above (`k8s/devops/configmap.yaml:337-341`, `src/devops_cli/config/settings.py:1568-1574`).

## Goals / Non-Goals

**Goals:**

- End a managed implement Workflow whose step pod is not in a ready state before the 15 minutes of guideline T5 pass, so the lane slot is free and a new attempt follows.
- Name the case of the not-ready pod in the Workflow mark, in the failure class of the item, and in the comment of the run, so the next occurrence names its own trigger.

**Non-Goals:**

- Making a pod ready: the pod keeps its containers (`k8s/devops/workflowtemplate-roadmap-implement.yaml:255-309`).
- The `prepare` init container of `roadmap-stage` (`k8s/devops/workflowtemplate-stage.yaml:139-147`, `docs/CLUSTER.md:106`).
- The alert rule and its 15-minute window, which is in the homelab environment tree.
- The cadence of the implement row.

## Decisions

### D1. Guard the pod conditions, not the `Unschedulable` reason

`_not_ready_for` replaces `_unschedulable_for` (`src/devops_cli/roadmap/implement/implement_deadline.py:183-191`): it reads `api.job_pods(job.name, workflow=True)` once per Workflow, as it does now, and takes the earliest `lastTransitionTime` among the conditions `PodScheduled`, `Initialized` and `Ready` whose `status` is not `True`. The seconds count from that time. A pod whose phase is `Succeeded` or `Failed` returns no time: the rule of `KubePodPhaseFailed` is another alert.

- Chosen: the three conditions. A pod the scheduler has not placed has no `Ready` condition at all (it has `PodScheduled=False`), and a pod whose init containers run has `Initialized=False` before it has a kubelet report of `Ready`: reading only `Ready` would miss the `Unschedulable` pod that the guard covers today.
- Rejected: a guard per Pending reason (image pull, init container, sidecar). Each leaves the next reason open, and none sees a `Running` pod whose container is not ready.

Sample source: https://kubernetes.io/docs/reference/kubernetes-api/workload-resources/pod-v1/

The two fields read the documented `PodCondition` (`type`, `status`, `reason`, `lastTransitionTime`) and `ContainerStatus` (`ready`, `state.waiting.reason`) of a pod. The first test, `test_a_pod_that_never_becomes_ready_ends_its_workflow_after_seven_minutes`, builds the pod of that shape.

### D2. The limit is 420 seconds

`CONST_ROADMAP_IMPLEMENT_NOT_READY_SECONDS = 420` replaces `CONST_ROADMAP_IMPLEMENT_UNSCHEDULABLE_SECONDS = 600` (`src/devops_cli/config/constants.py:4501`). The Service's next round after the limit is at most 7 minutes later while the unit runs (Context), so the Workflow ends at most 14 minutes after the pod stopped being ready — inside the 15 minutes of `docs/guidelines/kubernetes.md:33` and of the alert's `for: 15m`. At 600 seconds the last round could be at 17 minutes.

- Rejected: keeping 600 seconds for the unschedulable case and adding another limit. Two rules over one pod's state let the first round that sees the pod pick the weaker one, and the 600-second rule already ends at 17 minutes in the worst case.

### D3. One mark per case, no new class

The Workflow keeps the `roadmap.devops-cli/stalled` annotation that `_stall` writes (`src/devops_cli/roadmap/implement/implement_deadline.py:162-180`), and adds `roadmap.devops-cli/unschedulable` when the pod has `PodScheduled=False` with the reason `Unschedulable` (as today, `src/devops_cli/roadmap/implement/implement_submit.py:452-455`) or `roadmap.devops-cli/not-ready` otherwise. The report gives `unschedulable` its existing class (`docs/ROADMAP_WORKFLOW.md:289`), and the new mark the class `ci_infra` (action `retry`, `docs/ROADMAP_WORKFLOW.md:275`), so the item continues as a stall does (`openspec/specs/roadmap-implement-job/deadline/spec.md:109-135`).

- Chosen: the existing class `ci_infra`. Every class matcher of the dashboards and the rules must use a value of the taxonomy (`openspec/specs/roadmap-implement-job/record/spec.md:37-42`), and a new class would need a dashboard and alert pass for one mark.
- Rejected: `stalled` alone, which reports the class `timeout`: a pod that never became ready did not run out of time.

### D4. The mark carries the not-ready containers to the report

`JobPodSnapshot` (`src/devops_cli/k8s/cluster_job_api.py:162-169`) gains `not_ready_since` and `not_ready`, the second the containers of the pod whose `ready` is false, each as `name:reason` from its waiting state such as `main:PodInitializing` or `gateway-proxy:CrashLoopBackOff`, the init containers first and then the app containers. `_stall` (`src/devops_cli/roadmap/implement/implement_deadline.py:162-180`) writes them into the value of `roadmap.devops-cli/not-ready`, joined by `,`, or `true` when the pod names none. `_comment` (`src/devops_cli/roadmap/implement/implement_submit.py:341-376`) appends one line for that mark which names the value, as it appends the eviction line.

- Chosen: the annotation value. The Service kills the pods of the Workflow with `spec.shutdown: Terminate`, so the pod and its container statuses are gone when the report runs (`_pod_end_of`, `src/devops_cli/roadmap/implement/implement_submit.py:388-395`); the annotation is the one read that survives. Which non-ready state the pod of #10926 was in is not in this checkout, so the next occurrence names it in the report.
- Rejected: reading the pod again in `_report`. The pod is gone by then, and the read would add a request in each round.
- Rejected: only the class. The class `ci_infra` does not say which container of the pod was not ready.

### D5. The rule runs before the progress check

In `_watch` (`src/devops_cli/roadmap/implement/implement_deadline.py:194-223`) the not-ready branch stays where the unschedulable branch is: before the log digest. A pod of the unit that is not ready holds a lane slot and cannot finish its step, so a log line from a container of it does not keep the Workflow.

- Rejected: place it after the progress check. A step pod whose sidecar restarts keeps writing a log, and the run would hold the slot to the stall time.

## Risks / Trade-offs

- A first pull of the layer cache of a new runner image on a node takes longer than 420 seconds → the Workflow ends and the run is continued as `ci_infra`; the next attempt reads the layers that the node kept. A pod that stays not ready for 15 minutes breaks `docs/guidelines/kubernetes.md:33` in any case.
- A node that the cluster loses leaves the pod in phase `Unknown`: its `Ready` status is not `True`, so the Workflow ends at the next round, and the run retries elsewhere.
- The guard reads the pods of each managed Workflow once per round, as it does today. A Workflow with no Pod node is skipped before the read (`src/devops_cli/roadmap/implement/implement_deadline.py:240-242`), so the whole change adds no request.
- The alert still fires when the Service is down or its round fails: the Service is the guard, and its own alerts cover that.

## Open Questions

- Which non-ready state the pod of #10926 was in: no read of the cluster is in this checkout. The comment of the next occurrence names the containers and their waiting reasons.
- The `prepare` init container of `roadmap-stage` stays as it is: its pods are named `devops-cli-stage-...`, and it stays a measured cause of the alert (1 of 324 pods above 15 minutes, maximum 18 minutes, `docs/CLUSTER.md:106`) for a separate item.
