# Design

## Context

See `proposal.md` - Why. The current state that shapes the change:

- `manage_deadlines` skips a Workflow before it reads its log when
  `job.workflow and not job.has_running_pod` (`src/devops_cli/roadmap/implement/implement_deadline.py:201`).
- `ClusterJob.has_running_pod` defaults to `True` for Jobs
  (`src/devops_cli/k8s/cluster_job_api.py:133`). `_listed_workflow` sets it from
  `_workflow_has_running_pod`, which returns true only for a node of type `Pod` and phase
  `Running` (`:252-259`, `:283`). The docstring of the function cites #3105.
- `_watch` reads the log digest, computes `silence` from the annotation
  `roadmap.devops-cli/progress-at`, and calls `_stall` when `silence >=
  roadmap.implement.deadline_stall_seconds` (`implement_deadline.py:165-184`). `_digest` returns
  an empty string when the log is empty or the API refuses it (`:73-82`).
- `_stall` patches a Workflow with `spec.shutdown: Terminate` and the annotation
  `roadmap.devops-cli/stalled` set to the silence seconds (`implement_deadline.py:151-162`).
- `implement_workflow` creates the Workflow with `workflowTemplateRef` and `arguments` only
  (`src/devops_cli/k8s/cluster_job.py:379-410`), and WorkflowTemplate `roadmap-implement` sets
  `activeDeadlineSeconds: 14400` (`k8s/devops/workflowtemplate-roadmap-implement.yaml:56`). The
  `prepare` container template is at `:112`.
- A Workflow that waits on its item mutex has `status.nodes: {}` and
  `status.synchronization.mutex.waiting` (`tests/roadmap/implement/test_roadmap_implement_deadline.py:587-609`).
- `_watch` takes `last` from the annotation `progress-at` (`implement_deadline.py:172`) and
  computes `silence = int(moment - last)` (`:174`). `implement_workflow` writes `progress-at` once,
  at creation (`src/devops_cli/k8s/cluster_job.py:404`), and `_progress` writes it on a changed log
  digest (`implement_deadline.py:138`). A Workflow that waits on its item mutex or the `agent`
  semaphore has no pod and no log, so its `progress-at` stays at the creation time while it waits.
- WorkflowTemplate `roadmap-implement` sets `podGC.strategy: OnWorkflowSuccess` and
  `ttlStrategy.secondsAfterCompletion: 86400`
  (`k8s/devops/workflowtemplate-roadmap-implement.yaml:57-60`). A `Failed` Workflow keeps its pods
  until the TTL deletes the Workflow, up to 24 hours. The Service reads the pod log and the pod end
  of an ended Workflow in `_report` (`implement_submit.py:426-427`).
- A pod whose container waits in `PodInitializing` is in phase `Pending` and has no log line. The
  Kubernetes pod lifecycle documentation puts a pod whose containers have not started in phase
  `Pending` (https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-phase), and
  `docs/CLUSTER.md:32` notes that the `agent` init container reads as `PodInitializing` while it
  runs.

## Goals / Non-Goals

**Goals:**
- End the alert `KubeContainerWaiting` for a real reason: the stuck Workflow ends and its pods go
  away, not only the Workflow.
- Give the first pod of a Workflow that queued a full stall time, never less.
- Run the existing stall check for a managed implement Workflow that has any Pod node, including a
  `Pending` pod node.
- Skip a managed implement Workflow only when it has no Pod node.
- Name the Workflow field for what it reports: whether a Pod node exists.

**Non-Goals:**
- Change the `KubeContainerWaiting` alert rule in dan-petty/homelab.
- Change the stall, extension or ceiling settings, or their defaults of 4200, 5400 and 14400 s.
- Set `activeDeadlineSeconds` on the `prepare`, `agent` or `publish` templates.
- Change the admission policy or the Workflow body.
- Change a Workflow that waits on its item mutex or the `agent` semaphore with no pod.
- Change `activeDeadlineSeconds` or `ttlStrategy` of the WorkflowTemplate, or the `podGC` of any
  other WorkflowTemplate.

## Decisions

### D1. One field `has_pod` covers any Pod node

Rename `ClusterJob.has_running_pod` to `has_pod` at
`src/devops_cli/k8s/cluster_job_api.py:133`, with the same default `True` for Jobs.
Rename `_workflow_has_running_pod` to `_workflow_has_pod` at `:252` and remove the phase test at
`:257`, so the function returns true when `status.nodes` holds at least one entry with
`type == _POD_NODE`, in any phase: `Pending`, `Running`, `Succeeded`, `Failed` or `Unknown`.
`_listed_workflow` sets `has_pod=_workflow_has_pod(status)` at `:283`.

Add one field, `ClusterJob.pod_started: datetime | None = None`. `_listed_workflow` sets it to the
latest `startedAt` of the Pod nodes (a Pod node has `startedAt` from its creation, also in phase
`Pending`), and to `None` when the Workflow has no Pod node or a node has no time. D5 uses it.

The current field says "running pod" but the caller needs "a pod exists". The concrete Workflow of
#10051 has a `Pending` pod node and no `Running` node, so the old predicate answers false. The
probe that shows the current answer is `tests/k8s/test_k8s_cluster_job_api.py:1004`
(`wf-queued` holds `{"type": "Pod", "phase": "Pending"}` and asserts `has_running_pod is False`).

### D2. Skip only a Workflow with no Pod node

Change `src/devops_cli/roadmap/implement/implement_deadline.py:201` from
`if job.workflow and not job.has_running_pod:` to `if job.workflow and not job.has_pod:`.
Update the docstring of `manage_deadlines` to say that a Workflow with no Pod node, such as one
queued on its item mutex, is left alone.

The outcome for each Workflow state at the defaults:

- A Workflow with `status.nodes: {}` (item mutex or `agent` semaphore wait) has `has_pod` false.
  `manage_deadlines` skips it and patches nothing. The test
  `test_queued_implement_workflow_waiting_for_mutex_is_not_stalled` keeps this behavior.
- A Workflow with a `Pending` Pod node has `has_pod` true. `_watch` reads the log. The pod writes
  no line while it initializes, so `_digest` returns an empty string and no progress event sets
  `progress-at` ahead. When `silence` from `progress-at` reaches
  `roadmap.implement.deadline_stall_seconds` (4200 s by default, `config/defaults.py:1139`),
  `_stall` patches `spec.shutdown: Terminate` and `roadmap.devops-cli/stalled` with the silence
  seconds.
- A Workflow with a `Running` Pod node keeps its current behavior: a changed log extends the
  deadline, and a silence of the stall time terminates it.

The issue acceptance test `test_the_report_of_a_stalled_workflow_with_a_pending_pod` starts the
Workflow at `START`, gives it a `Pending` Pod node that started at `START`, leaves the log empty and
moves the clock by `STALL` (4200 s). The annotation `roadmap.devops-cli/progress-at` and the Pod
node both hold `START` (D5), so the silence equals `STALL`.
The test asserts `_created(kube)["spec"]["shutdown"] == "Terminate"` and
`_created(kube)["metadata"]["annotations"][STALLED] == str(STALL)`.

### D3. Keep the stall settings and the deadline of the WorkflowTemplate

Do not change the defaults 4200, 5400 and 14400 s (`src/devops_cli/config/defaults.py:1139-1141`)
or the WorkflowTemplate `activeDeadlineSeconds: 14400`
(`k8s/devops/workflowtemplate-roadmap-implement.yaml:56`). D6 changes only `podGC`. The stall stays above the longest
silent wait in which the runner writes no line, a command of 1800 s (`docs/CLUSTER.md:96`). A
running agent writes a line for each tool call, so valid long agent work keeps extending its
deadline. A `Pending` pod writes no line at all, so 4200 s bounds its wait at 70 minutes instead
of 4 hours.

### D4. Keep the cluster alert rule

`grep -c KubeContainerWaiting k8s/devops/monitoring/prometheus-rules-values.yaml` prints `0`, and
`docs/CLUSTER.md:5` puts the environment rules in dan-petty/homelab. The alert reports a stuck
pod. This change makes the Service end the stuck Workflow. It adds no alert rule to the product
base.

### D5. The stall clock starts when the newest pod node starts

In `_watch`, count the silence of a Workflow from the later of two times: `progress-at` and
`job.pod_started`. In code: `last = max(last, job.pod_started.timestamp())` when `job.workflow` and
`job.pod_started` is set (`implement_deadline.py:172-174`). A Job keeps its current clock.

Why: with D2 a Workflow with a Pod node is no longer skipped. A Workflow that queued for 4200 s or
more on the item mutex or the `agent` semaphore (the semaphore has 2 slots, and a run lasts up to
14400 s) has `silence >= 4200` when its first Pod node appears. The pod is `Pending`, so it writes
no log, and `progress-at` still holds the creation time. Without D5 the first round after D2 sends
`spec.shutdown: Terminate` to a Workflow that never had a pod. With D5 the clock restarts at the
start of the node, and the first pod gets the whole stall time. Each later step pod (`agent`,
`publish`, a retry) also restarts the clock, so a step pod that stays `Pending` is bounded from its
own start. A running pod that writes a line moves `progress-at` past `pod_started`, so a running
agent keeps its current behavior.

Rejected for this point: write `progress-at` when the Service first sees the Pod node. That is a
second patch with its own failure path and one more write in the round. The node time is already in
the status that the round lists, and it costs no request.

### D6. Delete the pods of an ended Workflow after a delay

Decision (owner rule: decide an open design question, then report): in WorkflowTemplate
`roadmap-implement` change `podGC` (`k8s/devops/workflowtemplate-roadmap-implement.yaml:59-60`) to
`strategy: OnWorkflowCompletion` and add `deleteDelayDuration: 10m`.

Why the stop alone is not enough: `OnWorkflowSuccess` keeps the pods of a `Failed` Workflow, and
`ttlStrategy` keeps the Workflow, so its pods, for up to 24 hours. A terminated Workflow ends
`Failed`. The pod then has phase `Failed` with reason `DeadlineExceeded`, but its container status
still reads `PodInitializing`, so the alert fires until the TTL. Live proof on 2026-12-16: the pods
`...-9743-a5851b-prepare-2599992253` and `...-269-db0ddc-prepare-2484859302` are in phase `Failed`
and in the alert, 9 hours and 7 hours after their Workflows ended. The alert fires at 3600 s of
waiting and the stall is 4200 s, so the alert fires first in any case. D6 does not stop the first
alert. It ends it.

Options checked against Argo v4.1.7 (`docs/fields.md`, `workflow/controller/pod_cleanup.go`,
`workflow/controller/pod/cleanup.go`):

- `OnPodCompletion` and `OnPodSuccess`: they act on a pod that completed. A pod that never started
  a container is not complete until the Workflow ends it, so they give no earlier delete, and
  `OnPodCompletion` also deletes the pod of a failed step before the Service reads its log.
- `labelSelector`: it selects pods by their labels. Labels are fixed when the pod is made, so no
  label tells a pod that never started from one that did.
- `OnWorkflowCompletion`: deletes each fulfilled pod when the Workflow phase is `Succeeded`,
  `Failed` or `Error`. The node of the stuck pod is `Failed` with `taskResultSynced: true`, so it
  qualifies. This is the smallest change: one value and one field in one manifest, no code.
- `deleteDelayDuration`: the default delay is 5 s. The Service reads the pod log and the pod end of
  an ended Workflow in the round that sees the end (`implement_submit.py:426-427`), and a round
  runs every 151 s. A delay of 10 minutes gives 4 rounds. A refused read gives an empty log and an
  empty end, so a restart of the Service longer than 10 minutes degrades one report and breaks
  nothing.

Loss of evidence, stated: 10 minutes after a Workflow ends `Failed`, its pods are gone, so
`kubectl describe pod`, `kubectl logs` and the pod events of that pod are no longer available.
These remain: the Workflow object for 24 hours (node phases, messages, exit codes), the report that
the Service posts on the item, the result line, and the pod logs that the log collectors of the
cluster send to Loki (the collectors `k8s-monitoring-alloy-logs` and `loki-0` run in the cluster;
this plan does not check the retention of Loki). The pod of the stuck case has no log at all. A
failed pod that did run keeps its log in Loki, not in the API server.

### D7. The cause of the 2 live pods is fixed, so no follow-up issue

The pods `...-9743-a5851b-prepare-2599992253` and `...-269-db0ddc-prepare-2484859302` show
`PodReadyToStartContainers False` with reason `PodSandboxNotReady`, the event `FailedMount`
(`object "devops"/"devops-cli-overrides" not registered`) and an init container in
`ContainerStatusUnknown` (exit 137, "The container could not be located when the pod was
terminated"). Both pods sit on one worker node. The projected volume `config` of those pods names
ConfigMap `devops-cli-overrides`, and `kubectl -n devops get cm devops-cli-overrides` answers
`NotFound`. Only `devops-cli-config-overrides` exists. Commit `c53a37b07` (#10167, on `main`) fixed
the name in the template, and the live WorkflowTemplate names `devops-cli-config-overrides`. The 3
newest implement Workflows ended `Succeeded`. So the cause is fixed at its source (rule 11) and the
check that it stays fixed is the alert itself. This plan files no issue and adds no code for it.
A pod that cannot start for another reason shows the same state, and D2, D5 and D6 bound it.

## Rejected alternatives

- **Set `activeDeadlineSeconds` on the `prepare` template.** The `prepare` template is
  `k8s/devops/workflowtemplate-roadmap-implement.yaml:112` and the step that runs it is at `:106`.
  A template deadline bounds the `prepare` step only. A `Pending` `agent` or `publish` pod keeps
  the same gap, and a short bound on `agent` kills valid long agent work. The Service already owns
  the per-step stall and `spec.shutdown: Terminate` (`implement_deadline.py:151-162`).
- **Change the `KubeContainerWaiting` alert rule in dan-petty/homelab.** The rule is not in this
  tree (`grep -c KubeContainerWaiting k8s/devops/monitoring/prometheus-rules-values.yaml` prints
  `0`; `docs/CLUSTER.md:5`). The alert shows a real pod that waits longer than the allowed time.
  Removing it hides the cause.
- **Keep `has_running_pod` and add a second field for a pending pod.** Both fields read the same
  `status.nodes` mapping (`cluster_job_api.py:252-259`). The Service asks one question, whether a
  Pod node exists, so two booleans add a second code path and a second test for no new answer.
- **Lower `roadmap.implement.deadline_stall_seconds` to 900 s to meet the Pending-pod guideline.**
  `docs/guidelines/kubernetes.md:33` sets T5, no pod stays `Pending` more than 15 minutes. The
  same stall setting governs a running runner Job, and the stall must stay above the longest wait
  in which the runner writes no line, a command of 1800 s (`docs/CLUSTER.md:96`). A stall of 900 s
  would kill a running Job during one command. The stall stays 4200 s, so this change bounds a
  `Pending` Workflow at 70 minutes and does not meet T5.
- **Delete the pod from the Service.** The Role `roadmap-service-jobs` allows `list` on `pods`, not
  `delete` (`docs/CLUSTER.md:90`). A delete needs a new verb, a policy change and new code, and
  Argo already offers `podGC`.
- **Exclude pods of phase `Failed` or `Succeeded` in the alert rule.** The rule lives in
  dan-petty/homelab (`docs/CLUSTER.md:5`), so the change is in another repository. It also leaves
  a dead pod in the namespace for 24 hours, and it hides no real cause.
- **Keep `OnWorkflowSuccess` and shorten `ttlStrategy`.** A TTL of 10 minutes deletes the Workflow
  and its status too, and the Service reads the Workflow list to see the end and to count the
  attempt. That risks more than a pod delete.
- **Skip on `status.synchronization` instead of the Pod node.** A Workflow on its item mutex holds
  `status.synchronization.mutex.waiting`
  (`tests/roadmap/implement/test_roadmap_implement_deadline.py:587-609`), but the synchronization
  field covers only a mutex or semaphore wait, and a Workflow with no pod yet for another reason
  also has no Pod node. The Pod node list already answers whether a pod exists.

## Risks / Trade-offs

- **A legitimate `Pending` pod that takes more than 70 minutes now ends its Workflow.** The pod
  writes no log line, so it gets no progress extension. At 4200 s the Service sets
  `spec.shutdown: Terminate`. -> That is the intended bound for a pod that waits longer than one
  hour (#10051). The next round reports the stall and the continuation rule can start a new
  Workflow for the item (`docs/CLUSTER.md:96`). The 70-minute bound is above the 15-minute T5
  guideline of `docs/guidelines/kubernetes.md:33`, because the stall also governs running Jobs
  that may wait 1800 s for a command (`docs/CLUSTER.md:96`).
- **The alert `KubeContainerWaiting` still fires while the pod waits.** The alert threshold in the
  issue is 15 minutes (the live alert fires at 3600 s); 4200 s is 70 minutes. The warning fires
  first. It ends 10 minutes after the Service terminates the Workflow, when `podGC` deletes the
  pod. The issue body's claim that the stall ends it before the threshold is wrong by arithmetic,
  and the claim in the first draft of this plan that the end of the Workflow ends the alert was
  wrong too (D6). -> The change bounds the stuck Workflow and its alert to about 80 minutes; it
  does not silence the first 15 minutes of a stuck pod. A pod that recovers before 70 minutes ends
  with no Service action.
- **A false stall for a Workflow that queued.** A Workflow that waited 4200 s or more on the item
  mutex or the `agent` semaphore has an old `progress-at`. With D2 alone the first round after its
  pod node appears would terminate it. -> D5 counts the silence from the start of the newest Pod
  node, and the test `test_a_workflow_queued_past_the_stall_time_is_not_stalled_when_its_pod_starts`
  fails if the clock goes back to `progress-at` alone.
- **Less evidence of a failed run.** The pods of a `Failed` implement Workflow are gone 10 minutes
  after the end (D6). -> The Workflow object, the report on the item and Loki keep the cause. If a
  run needs the pod, a person reads it within 10 minutes, or sets `deleteDelayDuration` higher in
  git.
- **A Service that is down for 10 minutes loses the log of one report.** -> The read returns an
  empty log and the report says that the Job left no result, as for a Job that is gone.
- **A rename touches two source files and two test files.** `git grep -n has_running_pod
  src/ tests/` prints 7 lines in 3 files (the deadline test holds no such name), and the change
  updates all 7. -> The integration group runs `! git grep -n has_running_pod src/ tests/` so no
  old name stays.

## Migration Plan

1. Merge the change. The Service image reaches the cluster through the release and Image Updater.
   No manifest, Secret or stored record changes.
2. Argo CD syncs the manifest. The two pods that fail now stay until their Workflows pass the TTL
   or a person deletes them, because the new `podGC` acts on a Workflow at its end. The controller
   reads the new `podGC` of a running Workflow from its stored copy of the template, so only a
   Workflow made after the sync gets it.
3. After the next managed implement Workflow whose step pod stays `Pending` past
   `roadmap.implement.deadline_stall_seconds`, the Service patches `spec.shutdown: Terminate` and
   `roadmap.devops-cli/stalled` on it, and the report on the item names the stall. The live check of
   follow-up check then shows that its pod is gone 10 minutes after the end and that the alert has no
   series for it.
4. Rollback: revert the change and release. No data migration is necessary.

## Open Questions

- Does the Loki retention of the cluster cover a failed implement pod? This plan does not check it.
  The decision D6 does not depend on it, because the Workflow object and the item report stay.
- What `for:` duration does the cluster rule `KubeContainerWaiting` use? The issue body says 15
  minutes, but the rule lives in dan-petty/homelab (`docs/CLUSTER.md:5`), so this checkout cannot
  show its expression. The arithmetic of this plan holds for any threshold below 4200 s: the
  stall ends the Workflow later than that threshold.
