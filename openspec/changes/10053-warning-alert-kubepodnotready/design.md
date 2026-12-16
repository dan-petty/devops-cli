# Design

## Context

- WorkflowTemplate `roadmap-implement` (`k8s/devops/workflowtemplate-roadmap-implement.yaml`) has the steps `prepare`, `agent` and `publish` (`:106-112`), a Workflow deadline of 14400 s (`:56`), `ttlStrategy.secondsAfterCompletion: 86400` (`:57-58`) and `podGC.strategy: OnWorkflowSuccess` (`:59-60`). The Workflow admission policy `roadmap-service-workflows` admits on UPDATE only `spec.activeDeadlineSeconds`, `spec.shutdown: Terminate` and the annotations `roadmap.devops-cli/progress`, `roadmap.devops-cli/progress-at` and `roadmap.devops-cli/stalled` (`k8s/devops/roadmap-service/admissionpolicy-workflows.yaml:58,65-69`), and a test evaluates those expressions (`tests/k8s/test_k8s_cluster_job.py:534`).
- The Service's watch of an implement Workflow is `manage_deadlines` (`src/devops_cli/roadmap/implement/implement_deadline.py:187-219`), called at the start of each round (`src/devops_cli/roadmap/implement/implement_submit.py:979`). It skips a Workflow that has no running pod (`implement_deadline.py:201-202`), measures a stall by the silence of the log since the annotation `progress-at` (`:165-174`) and stops the Workflow with `api.patch_workflow(name, shutdown="Terminate", annotations={... "stalled": ...})` (`:151-162`, `src/devops_cli/k8s/cluster_job_api.py:639-666`).
- `api.job_pods(name, workflow=True)` lists the pods of a Workflow by the label `workflows.argoproj.io/workflow=<name>` (`cluster_job_api.py:287-289,738-748`) and gives `phase` and the end of the container (`:151-155,183-195`); it has no creation time. The Service role allows `list` on pods (`docs/CLUSTER.md:90`).
- The report of an ended Workflow reads the newest pod of the Workflow, its log and its end, after the Workflow ended (`implement_submit.py:426-427`), and prints a comment when it stops the item (`:326-364,432-440`). A stall is named with the annotation `roadmap.devops-cli/stalled` and gives the class `timeout` from `_failure_of(..., stalled=True)` (`:435-437,296-310`). A stop with no log and no pod end gives the class `ci_infra` (`src/devops_cli/roadmap/failure.py:449-467`).
- The implement row runs at `interval_minutes: 30` and at `backlog_interval_minutes: 7` while it counts `backlog_threshold: 1` or more items (`k8s/devops/configmap.yaml:331-333`); `implement` counts the Jobs that its round created plus 1 while a Job of the repository runs (`docs/CLUSTER.md:70`). A due row starts at a tick of 151 s (`docs/CLUSTER.md:96`).
- The `argo` binary of the image is v4.1.7: `argo lint --offline` accepts `podGC.strategy: OnPodCompletion` and `deleteDelayDuration: 10m`, and rejects an unknown strategy. The binary's Workflow UI reads `podGC.deleteDelayDuration` (`json:"deleteDelayDuration,omitempty"`) and shows `Logs may not appear for pods that are deleted unless you have configure`.

## Goals / Non-Goals

**Goals:**

- Delete each step pod of an implement Workflow when the step completes, so a Failed pod does not stay not ready until the Workflow succeeds.
- Stop an implement Workflow whose pod is in phase `Pending` or `Unknown` and is at least 600 s old, so Argo deletes the pod.
- Name the stop in the report comment of the item, and keep the evidence of the failure class of a Workflow that ended without a result.
- Prove both with commands that can run again.

**Non-Goals:**

- No change to the alert rule `KubePodNotReady` or its 15-minute hold; they are in dan-petty/homelab.
- No change to the row interval of the implement row, to `continuations_per_item` or to the clear rules of a stop.
- No archive of the pod logs, and no new dependency.
- No change to a stage, split or other runner template.

## Decisions

### D1: `podGC.strategy: OnPodCompletion` with `deleteDelayDuration: 10m`

The template sets `podGC.strategy: OnPodCompletion` and `podGC.deleteDelayDuration: 10m` (`k8s/devops/workflowtemplate-roadmap-implement.yaml:59-60`). Argo deletes each step pod 10 minutes after the step completes. That deletes a Failed `prepare` pod without the Workflow ending, and it keeps the pod for the report of the round that reports the ended Workflow: the round runs at most every 7 minutes plus a tick of 151 s (`docs/CLUSTER.md:96`, `k8s/devops/configmap.yaml:332`), and it reads the pod at `implement_submit.py:426-427`. 10 minutes is below the 15-minute hold of `KubePodNotReady` (`docs/guidelines/kubernetes.md:33`), so the pod of a completed step stays not ready below the hold. Without the delay, the `argo` UI of the image warns that the logs of a deleted pod do not appear, so a Workflow that ended without a result would lose the log, the eviction message and the exit status that `_failure_of` and `_comment` read (`implement_submit.py:296-310,326-364,426-427`).

### D2: The pending time is measured from the creation time of the pod

`JobPodSnapshot` gets `created: datetime | None`, filled in `_pod_snapshot` from `pod.metadata.creation_timestamp` (`cluster_job_api.py:151-155,183-195`). A pod is in phase `Pending` from its creation, so for a Pending pod the age is the time in the phase. A pod in phase `Unknown` can have run before, so the rule stops it when its age is at least 600 s, which can be sooner than 600 s in `Unknown`. No state is written to the Workflow to measure the time, and no state can be stale when a retried step creates a new pod.

### D3: The watch stops the Workflow with `spec.shutdown: Terminate` and the annotation `roadmap.devops-cli/pod-pending`

`_stop_stuck_pod` runs in `manage_deadlines` before the skip of a Workflow that has no running pod (`implement_deadline.py:201-202`). It acts only on a Workflow (`job.workflow`), in state `RUNNING`, managed by the Service (`is_managed`, `:68-70`), without the annotation `roadmap.devops-cli/pod-pending`, and it checks each pod from `api.job_pods(job.name, workflow=True)`. For a pod in phase `Pending` or `Unknown` with `created` not None and `moment - created.timestamp() >= CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS` (600), it patches `spec.shutdown: Terminate` and sets `roadmap.devops-cli/pod-pending` to the seconds since the creation of the pod (`api.patch_workflow`, `cluster_job_api.py:639-666`), then logs the Workflow name, the phase and the seconds with the message `implement_deadline_pod_pending`. A refused list of pods (`ClusterJobError`) patches nothing and raises no error from the round; a refused patch raises as the present stop does (`manage_deadlines` docstring, `implement_deadline.py:187-200`).

The annotation makes the stop visible to the report: `_report` reads it from the ended Workflow (`implement_submit.py:435`), `_comment` prints `implement_job_report_pod_pending` with the seconds, and the stop follows the present path (`:440-487`). The Workflow admission policy must admit the annotation on UPDATE, so `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml:65-69` adds `roadmap.devops-cli/pod-pending` to its 2 annotation lists and to its message, and the CEL test at `tests/k8s/test_k8s_cluster_job.py:534` adds an UPDATE that sets it. The constants are `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS = 600` and `CONST_ROADMAP_IMPLEMENT_ANNOTATION_POD_PENDING = "roadmap.devops-cli/pod-pending"` in `src/devops_cli/config/constants.py`; the limit table `tests/roadmap/test_roadmap_limit_classes.py` names the first as `kept`, with the 15 minutes of the hold and the row cadence as the reason.

### D4: The report keeps the class of the evidence and the stop clear rules

The report makes no other change: a stopped Workflow that left no result gives the class of its log and pod, which with no pod and no log is `ci_infra` (`failure.py:449-467`), an action `retry` (`failure.py:168`). So the existing clear rule `continue` can start up to `continuations_per_item` (`k8s/devops/configmap.yaml:354`, 4 in the cluster) more Jobs, and the item then stays Blocked until a clear rule such as the comment `implement: retry` clears the stop. The change does not add a class or a clear rule.

## Rejected alternatives

- **A step deadline only.** The Workflow deadline is 14400 s (`workflowtemplate-roadmap-implement.yaml:56`), and the watch skips a Workflow with no running pod (`implement_deadline.py:201-202`), so a deadline does not remove a pod that stays Pending before 15 minutes. The issue also rejected it.
- **An exclusion of Argo Workflow pods in the alert rule.** The rule `KubePodNotReady` and its 15-minute hold are in dan-petty/homelab, not in this tree; guideline T5 keeps the alert as the check for a pod that stays Pending (`docs/guidelines/kubernetes.md:33`).
- **A clock in an annotation, set at the first round that sees the Pod.** The row runs at most every 7 minutes plus a tick of 151 s (`docs/CLUSTER.md:96`, `configmap.yaml:332`), so the clock starts up to one interval after the creation of the pod and the stop comes later than with the creation time; and the annotation would need to be cleared when the pod leaves the phase. The creation time is in the pod object (`cluster_job_api.py:183-195`) and needs no state.
- **15 minutes or 5 minutes.** 15 minutes equals the hold (`docs/guidelines/kubernetes.md:33`), so the alert fires before the stop; the issue rejected 5 minutes because the pull of a large image can take longer (issue text).
- **Reuse of `roadmap.devops-cli/stalled` and `_stall`.** The value of that annotation is the silence since `progress-at` (`implement_deadline.py:171-174`), which for a Workflow that waited on its mutex includes the wait before the pod existed; the report names it as a stall and `_failure_of` gives the class `timeout` with the exit status 143 of a stalled Workflow (`implement_submit.py:296-310,435-437`). The pod-pending stop is not a stall.

## Risks / Trade-offs

- **The stop is at the round after 600 s, and the row runs at most every 7 minutes plus 151 s** (`docs/CLUSTER.md:96`, `k8s/devops/configmap.yaml:331-333`). A pod created just after a round can stay Pending up to about 19.5 minutes (600 s plus at most 571 s) and so up to about 4.5 minutes beyond the 15 minutes of the hold (`docs/guidelines/kubernetes.md:33`). The issue assumes a sweep every 5 minutes; this tree has no such sweep. The change keeps the 600 s that the issue requires and adds no compensating rule. The post-release read shows the actual times.
- **Whether the controller of Argo v4.1.7 honors `deleteDelayDuration` is not provable in this checkout.** The field is in the API struct of the `argo` binary (`json:"deleteDelayDuration,omitempty"`) and its UI names it, and `argo lint --offline` accepts it. If the controller ignores it, Argo deletes the pod of a failed step at once; the report still stops the item, but its comment does not have the log excerpt and gives the class `ci_infra` (the default of `classify_failure`, `failure.py:449-467`) instead of e.g. `oom` (137). The Workflow status keeps `ClusterJob.exit_code` from the pod nodes (`cluster_job_api.py:132,230-243`), so a follow-up can read that exit code when the pod is gone.
- **The Workflow admission policy must sync before the Service that sets the annotation.** The policy comes from `k8s/devops` of this repository through the release tag; the Service image follows Image Updater (`docs/CLUSTER.md:95`). Until the homelab tag bump merges, a patch of the annotation is refused and the round fails; the WorkflowTemplate `podGC` change needs the same bump. Merge the tag bump right after the release.
- **The Workflows that run at the release keep `OnWorkflowSuccess`**: `podGC` is in the Workflow object that Argo creates from the template. The watch stops their Pending pods as soon as the policy admits the annotation.
- **A refused list of pods leaves a Pending pod for one more round**: `job_pods` raises, `_stop_stuck_pod` returns, and the next round tries again.

## Open Questions

- Does the controller of Argo v4.1.7 honor `podGC.deleteDelayDuration` for the pod of a failed step? The post-release read of the comment of a failed implement run with no result confirms or refutes it. If it ignores the field, the follow-up reads `ended.exit_code` in the report when the pod is gone.
- Should a pod that stays Pending be stopped in less than 15 minutes from its creation? With the 600 s of the issue the stop can come up to about 19.5 minutes after the creation (see Risks). A shorter pending time (the issue rejected 5 minutes) or a shorter row interval would close the gap; this change stays with the 600 s of the issue.
- The phase of the pod of #10053 is Pending or Failed; the alert rule is in dan-petty/homelab and its history is not in this tree. The change covers both phases.
- The `kubectl -n devops get pods -o wide` read is a snapshot: a pod that the Service stopped and Argo deleted before the read is not in the output. The alert history in homelab is the complete record of the window.
