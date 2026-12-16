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
deadline. A `Pending` pod writes no line at all, so the stall bounds its wait at 70 minutes (4200
s, the code default) or 140 minutes (8400 s, `k8s/devops/configmap.yaml:352`, the cluster value)
instead of 4 hours.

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
`strategy: OnWorkflowCompletion` and add `deleteDelayDuration: 30m`.

Why the stop alone is not enough: `OnWorkflowSuccess` keeps the pods of a `Failed` Workflow, and
`ttlStrategy` keeps the Workflow, so its pods, for up to 24 hours. A terminated Workflow ends
`Failed`. The pod then has phase `Failed` with reason `DeadlineExceeded`, but its container status
still reads `PodInitializing`, so the alert fires until the TTL. Evidence on 2026-12-16 (earlier
that day): the pods `...-9743-a5851b-prepare-2599992253` and
`...-269-db0ddc-prepare-2484859302` were in phase `Failed` and in the alert, 9 hours and 7 hours
after their Workflows ended. A person removed them by hand later that day, so no command shows
them again (see the proposal, Why). The alert rule holds `for: 1h` (dan-petty/homelab
`k8s/monitoring/prometheus-values.yaml`), so it fires at 3600 s of waiting and the stall (4200 s or
8400 s) is later in any case. D6 does not stop the first alert. It ends it.

Options checked against Argo v4.1.7 (`docs/fields.md`, `workflow/controller/pod_cleanup.go`,
`workflow/controller/pod/cleanup.go`):

- `OnPodCompletion` and `OnPodSuccess`: they act on a pod that completed. A pod that never started
  a container is not complete until the Workflow ends it, so they give no earlier delete.
  `OnPodCompletion` is rejected for a second reason: it deletes the pod of a failed step before the
  Service reads its log and its end (`implement_submit.py:426-427`). The sibling plan #10053 first
  named it; D8 records why this plan wins.
- `labelSelector`: it selects pods by their labels. Labels are fixed when the pod is made, so no
  label tells a pod that never started from one that did.
- `OnWorkflowCompletion`: deletes each fulfilled pod when the Workflow phase is `Succeeded`,
  `Failed` or `Error`. The node of the stuck pod is `Failed` with `taskResultSynced: true`, so it
  qualifies. This is the smallest change: one value and one field in one manifest, no code.
- `deleteDelayDuration`: the default delay is 5 s. The value comes from the real read times, not
  from the scheduler tick. The first version of this plan wrote "a round runs every 151 s, so 10
  minutes gives 4 rounds". That was wrong: 151 s is the tick of the scheduler
  (`DEFAULT_SERVICE_POLL_INTERVAL_SECONDS`, `src/devops_cli/config/defaults.py:1399`;
  `docs/CLUSTER.md:96`), not the gap between rounds of the `implement` row.

The two readers of the pods of an ended Workflow, with their gaps:

1. The `implement` row. `_report_ended` runs once at the start of each row round
   (`implement_submit.py:978`), and `_report` reads the log and the pod end
   (`implement_submit.py:426-427`). The row runs every `interval_minutes` 30, or every
   `backlog_interval_minutes` 7 while the queue holds 1 or more items (`k8s/devops/configmap.yaml:
   328-333`; `docs/CLUSTER.md:70`). The queue of the `implement` row counts the Jobs the round made
   plus 1 while a Job of the repository runs (`docs/CLUSTER.md:70`), and a Workflow can start only
   from a round that counted it, so the gap is 7 minutes while a Workflow runs. The scheduler tests
   `now - last_run >= interval` at each tick of 151 s (`roadmap/run.py:1875-1886`). A Workflow that
   ends just after a round starts is reported at the first tick 420 s or more later: at most 420 s
   plus 151 s, 571 s, about 9.5 minutes. With a delay of 10 minutes the margin was 29 s.
   A report whose write fails is sent again at the next round
   (`_report`, "a write that fails is reported again"), so one retry doubles the gap to 1142 s.
2. The `recover` row. `recover_checkouts` lists the pods of each checked-out unit that has not
   `Succeeded` (`checkout.py:490-493`), and for an implement unit only after `implement.job_state`
   is `failed` or `gone` (`checkout.py:65-67`, `:369`). The row runs every 3 minutes
   (`DEFAULT_ROADMAP_RECOVER_INTERVAL_MINUTES`, `defaults.py:1162`), so at most 180 s plus 151 s,
   331 s, after the report.

The worst case without a disruption is 571 s + 331 s = 902 s, 15 minutes. A delay of 30 minutes
(1800 s) is about twice that, and it also covers one report retry (1142 s + 331 s = 1473 s). The
case in which the backlog gap does not apply (the 30 minute gap) needs a Workflow with no counted
Job, which cannot be: the round that made the Workflow counted it. A manual or webhook round only
makes a read earlier. A Service restart is the remaining case: a rollout drains for up to 600 s
(`docs/CLUSTER.md`, item 21) and the new pod runs a due row at its first tick, so a restart inside
the window delays the report by about 10 to 12 minutes, which the 30 minute delay still covers.
This plan does not measure the restart time of the Service pod; the figure is an estimate.

Cost of 30 minutes in place of 10: the alert for a stuck pod lasts 20 minutes longer. With the
cluster stall of 8400 s, the alert fires from 3600 s and the pod goes at 10200 s to 10771 s of
waiting (8400 s to 8971 s for the stop, the gap of the row, plus 1800 s), about 110 to 120 minutes
of firing; at the code default of 4200 s the figures are 6000 s to 6571 s and 40 to 50 minutes.
That is a bounded time the plan states, and it replaces up to 24 hours.

What a late report reads, stated: after the pod is deleted, `pod_end` returns an empty `PodEnd()`
with no error (`cluster_job_api.py:767-768`) and `log_tail` returns an empty string (`:712-713`),
so a refused read is not the case: the read succeeds and finds nothing. `_failure_of`
(`implement_submit.py:296-323`) then calls `classify_failure` with empty evidence. A Workflow that
ended with no result line and was not stalled gets `ci_infra` (`failure.py:40`, `:468`; action
retry), and an OOMKilled or evicted pod would lose its class `oom` or `evicted`. A stalled
Workflow is safe: `_failure_of` forces the exit status 143 for it. With the 30 minute delay this
needs a Service outage of more than about 20 minutes between the end of the Workflow and the
report. Decision: add no code that takes the class from the Workflow node message and the exit
code (`_main_exit_code`) when the pod is gone. Rule 2 forbids compensating code unless a case
needs it, the case needs an outage longer than the delay, its worst effect is one retry of one
item with a wrong class, and the delay is the fix at the source. If the live check shows a late
report, the change to make is a longer delay in git.

Loss of evidence, stated: 30 minutes after a Workflow ends `Failed`, its pods are gone, so
`kubectl describe pod`, `kubectl logs` and the pod events of that pod are no longer available.
These remain: the Workflow object for 24 hours (node phases, messages, exit codes), the report that
the Service posts on the item, the result line, and the pod logs that the log collectors of the
cluster send to Loki (D7). The pod of the stuck case has no log at all. A failed pod that did run
keeps its log in Loki, not in the API server.

### D7. The cause of the 2 live pods is fixed, so no follow-up issue

The pods `...-9743-a5851b-prepare-2599992253` and `...-269-db0ddc-prepare-2484859302` showed
`PodReadyToStartContainers False` with reason `PodSandboxNotReady`, the event `FailedMount`
(`object "devops"/"devops-cli-overrides" not registered`) and an init container in
`ContainerStatusUnknown` (exit 137, "The container could not be located when the pod was
terminated"). Both pods sat on one worker node. The projected volume `config` of those pods named
ConfigMap `devops-cli-overrides`, and `kubectl -n devops get cm devops-cli-overrides` answers
`NotFound`. Only `devops-cli-config-overrides` exists. Commit `c53a37b07` (#10167, on `main`) fixed
the name in the template, and the live WorkflowTemplate names `devops-cli-config-overrides`. The 3
newest implement Workflows ended `Succeeded`. So the cause is fixed at its source (rule 11) and the
check that it stays fixed is the alert itself. This plan files no issue and adds no code for it.
A pod that cannot start for another reason shows the same state, and D2, D5 and D6 bound it.

The link to the pod of #10051 is not proved. That pod,
`devops-cli-implement-homelab-1335-38cb19-prepare-2628450268`, belongs to a Workflow that no longer
exists: `kubectl -n devops get workflow devops-cli-implement-homelab-1335-38cb19` answers
`NotFound`, and its pod is gone, so its status and events cannot be read. The cause above is
proved for the 2 pods that this plan read, which share the waiting state `PodInitializing` and the
Workflow template with the pod of #10051. This plan does not claim that the pod of #10051 had the
same mount error. The bound of D2, D5 and D6 does not depend on that cause.

Loki, the open question of the first draft, answered on 2026-12-16 with read-only commands:
`kubectl -n logging get cm loki` holds `retention_period: 720h` and `retention_enabled: true` (30
days). The `alloy-logs` configuration (`kubectl -n monitoring get cm k8s-monitoring-alloy-logs`)
drops a pod only when its annotation `logs.grafana.com/pods.enabled` is `false`, `no` or `skip`,
and it drops lines of level `debug`. Namespace `devops` is not dropped. So the log of a failed
implement pod that did run stays in Loki for 30 days after the pod goes. This plan did not query
Loki for the log of one implement pod, so it does not prove that such a pod has log lines there;
a pod that never started a container has none.

### D8. Order against the sibling plan #10053 (PR #10224)

#10053 (alert `KubePodNotReady`, folder `openspec/changes/10053-*`, branch
`fix/10053-warning-alert-kubepodnotready`) edits the same files: the `podGC` lines of the
WorkflowTemplate (first `OnPodCompletion` with `10m`), the skip at `implement_deadline.py:201`,
`cluster_job_api.py`, `docs/CLUSTER.md:92-96` and the same tests. It modifies the requirement
"Queued implement Workflows are not stalled while waiting for synchronization", which this plan
renames to "Queued Workflow without a pod node stays". It adds a 600 s stop for a Pending pod.
Rule 1 and the owner note forbid parallel builds on the same files. Decision:

- #10051 is built first. This plan owns the `podGC` change, the `has_pod` rename, the requirement
  rename and the pod-start silence clock `pod_started`.
- #10053 is built after the merge of this plan and uses the live names (`has_pod`,
  `pod_started`, the renamed requirement). It does not change `podGC` again.
- `OnPodCompletion` is rejected. It deletes a failed step pod as soon as the step completes (after
  its delay), before the Service reads the log and the end of the pod in `_report`. With
  `OnWorkflowCompletion` the pod waits for the end of the Workflow and then for the delay, and the
  reader gaps of D6 fit inside it.
- The stall of this plan for a `Pending` pod (4200 s by default, 8400 s in the cluster) is a bound.
  The 600 s Pending stop of #10053 may shorten it later. This plan does not depend on it.
- This plan names #10053 with no closing keyword and does not edit its folder.

### D9. The check-out reader loses at most one class label

`checkout._free_stale_unit` calls `api.job_pods(unit, workflow=workflow)` for each checked-out unit
that has not `Succeeded` (`src/devops_cli/roadmap/checkout.py:490-493`).
`_classify_with_job` (`checkout.py:444-450`) uses `_pod_failure_class(pods)` to classify a `Failed`
Workflow: `oom` from a container reason, `evicted` from a pod reason. With the pods gone the
function finds none. The Workflow then takes the next two rules: `evicted` when it is a Workflow
with no exit code (`:446-449`), else `failed` (`:450`). So the result of a Workflow whose pod was
OOMKilled changes from `oom` to `failed` when the read comes after the delete, and `evicted`
stays `evicted` only when Argo read no exit code.

Does it matter? The class goes into `<job>.job_result` and a `log_job_result` line
(`checkout.py:309-318`, `:525-533`). Only a success result resets the attempt count
(`SUCCESS_RESULTS`, `checkout.py:317`), and `oom`, `evicted` and `failed` are none. The class of
the retry decision is the failure class of the report (`_failure_of`, D6), not this one. So the
loss is a label in the record and in the log line.

The cadence: an implement unit is read here only after the report has set `implement.job_state` to
`failed` or `gone` (`checkout.py:65-67`, `:369`), and the row runs every 3 minutes. The report
comes at most 571 s after the end and this read at most 331 s later, 15 minutes in the worst case,
inside the delay of 30 minutes. So the pods are present for this reader unless a Service outage
passes the delay.

Decision: no code and no new test. The case needs an outage longer than the delay, and its effect
is one label. A test would assert a label in an unlikely path (rule 2, rule 4). The stage unit,
which the same function reads, is a Workflow of another template and does not use this `podGC`.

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

- **A legitimate `Pending` pod that takes longer than the stall now ends its Workflow.** The pod
  writes no log line, so it gets no progress extension. At 4200 s (code default) or 8400 s
  (cluster) the Service sets `spec.shutdown: Terminate`. -> That is the intended bound for a pod
  that waits longer than one hour (#10051). The next round reports the stall and the continuation
  rule can start a new Workflow for the item (`docs/CLUSTER.md:96`). The bound is above the
  15-minute T5 guideline of `docs/guidelines/kubernetes.md:33`, because the stall also governs
  running Jobs that may wait 1800 s for a command (`docs/CLUSTER.md:96`).
- **The alert `KubeContainerWaiting` still fires while the pod waits.** The live rule holds `for:
  1h`, so it fires at 3600 s; the issue body names 15 minutes and is wrong. The stall is later
  than 3600 s at both values, so the alert fires first. It ends when `podGC` deletes the pod, 30
  minutes after the Service terminates the Workflow. The claim in the issue body that the stall
  ends the alert before its threshold is wrong by arithmetic, and the claim in the first draft of
  this plan that the end of the Workflow ends the alert was wrong too (D6). -> With the cluster
  stall of 8400 s, the pod goes at 10200 s to 10771 s of waiting and the alert fires for about 110
  to 120 minutes; at 4200 s, 40 to 50 minutes. Both replace up to 24 hours. A pod that recovers
  before the stall ends with no Service action.
- **A false stall for a Workflow that queued.** A Workflow that waited 4200 s or more on the item
  mutex or the `agent` semaphore has an old `progress-at`. With D2 alone the first round after its
  pod node appears would terminate it. -> D5 counts the silence from the start of the newest Pod
  node, and the test `test_a_workflow_queued_past_the_stall_time_is_not_stalled_when_its_pod_starts`
  fails if the clock goes back to `progress-at` alone.
- **Less evidence of a failed run.** The pods of a `Failed` implement Workflow are gone 30 minutes
  after the end (D6). -> The Workflow object, the report on the item and Loki keep the cause. If a
  run needs the pod, a person reads it within 30 minutes, or sets `deleteDelayDuration` higher in
  git.
- **A Service that is down for more than about 20 minutes loses the class of one report.** The
  read of a deleted pod is not refused: it returns an empty log and an empty end. A failed
  Workflow with no result line then gets class `ci_infra` (action retry) in place of `oom` or
  `evicted`; a stalled Workflow keeps its class (D6). The recover row loses one class label (D9).
  -> The delay of 30 minutes is twice the worst reader gap of 902 s. No compensating code is
  added. A longer delay in git is the remedy.
- **A rename touches two source files and two test files.** `git grep -n has_running_pod
  src/ tests/` prints 7 lines in 3 files (the deadline test holds no such name), and the change
  updates all 7. -> The integration group runs `! git grep -n has_running_pod src/ tests/` so no
  old name stays.

## Migration Plan

1. Merge the change. The Service image reaches the cluster through the release and Image Updater.
   No manifest, Secret or stored record changes.
2. Argo CD syncs the manifest. A Workflow that ended before the sync keeps its pods until its TTL
   or until a person deletes them, because the new `podGC` acts on a Workflow at its end. The
   controller reads the new `podGC` of a running Workflow from its stored copy of the template, so
   only a Workflow made after the sync gets it.
3. The live check (tasks, Workflow follow-up) proves the delete on the first implement Workflow that
   was made after the sync and ended `Failed` at least 35 minutes ago: its pods are gone, and the
   alert has no series for it. A Workflow whose step pod stayed `Pending` past
   `roadmap.implement.deadline_stall_seconds` also carries `spec.shutdown: Terminate` and
   `roadmap.devops-cli/stalled`. If no such Workflow ends within 14 days of the sync, the agent
   reports the delete as unproven in one comment and keeps the manifest check of task 2.1 as the
   only proof; it builds no test Workflow.
4. Rollback: revert the change and release. No data migration is necessary.

## Open Questions

- Does Loki hold the log of one failed implement pod? Retention (30 days) and the collector
  configuration are checked (D7). A query for one pod was not run, because this plan allows only
  `kubectl` reads and `devops prometheus query`. The decision D6 does not depend on it, because
  the Workflow object and the item report stay.
- Which Workflow end phase does the first live proof use? The check needs a `Failed` implement
  Workflow after the sync. The fallback of the Migration plan sets the 14-day limit.
