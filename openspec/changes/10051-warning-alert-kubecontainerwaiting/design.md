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
- A pod whose container waits in `PodInitializing` is in phase `Pending` and has no log line. The
  Kubernetes pod lifecycle documentation puts a pod whose containers have not started in phase
  `Pending` (https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-phase), and
  `docs/CLUSTER.md:32` notes that the `agent` init container reads as `PodInitializing` while it
  runs.

## Goals / Non-Goals

**Goals:**
- Run the existing stall check for a managed implement Workflow that has any Pod node, including a
  `Pending` pod node.
- Skip a managed implement Workflow only when it has no Pod node.
- Name the Workflow field for what it reports: whether a Pod node exists.

**Non-Goals:**
- Change the `KubeContainerWaiting` alert rule in dan-petty/homelab.
- Change the stall, extension or ceiling settings, or their defaults of 4200, 5400 and 14400 s.
- Set `activeDeadlineSeconds` on the `prepare`, `agent` or `publish` templates.
- Change WorkflowTemplate `roadmap-implement`, the admission policy or the Workflow body.
- Change a Workflow that waits on its item mutex or the `agent` semaphore with no pod.

## Decisions

### D1. One field `has_pod` covers any Pod node

Rename `ClusterJob.has_running_pod` to `has_pod` at
`src/devops_cli/k8s/cluster_job_api.py:133`, with the same default `True` for Jobs.
Rename `_workflow_has_running_pod` to `_workflow_has_pod` at `:252` and remove the phase test at
`:257`, so the function returns true when `status.nodes` holds at least one entry with
`type == _POD_NODE`, in any phase: `Pending`, `Running`, `Succeeded`, `Failed` or `Unknown`.
`_listed_workflow` sets `has_pod=_workflow_has_pod(status)` at `:283`.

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
Workflow at `START`, leaves the log empty and moves the clock by `STALL` (4200 s). The annotation
`roadmap.devops-cli/progress-at` is written at Workflow creation from the round clock
(`implement_workflow` in `src/devops_cli/k8s/cluster_job.py:404`), so the silence equals `STALL`.
The test asserts `_created(kube)["spec"]["shutdown"] == "Terminate"` and
`_created(kube)["metadata"]["annotations"][STALLED] == str(STALL)`.

### D3. Keep the stall settings and the WorkflowTemplate

Do not change the defaults 4200, 5400 and 14400 s (`src/devops_cli/config/defaults.py:1139-1141`)
or the WorkflowTemplate `activeDeadlineSeconds: 14400`
(`k8s/devops/workflowtemplate-roadmap-implement.yaml:56`). The stall stays above the longest
silent wait in which the runner writes no line, a command of 1800 s (`docs/CLUSTER.md:96`). A
running agent writes a line for each tool call, so valid long agent work keeps extending its
deadline. A `Pending` pod writes no line at all, so 4200 s bounds its wait at 70 minutes instead
of 4 hours.

### D4. Keep the cluster alert rule

`grep -c KubeContainerWaiting k8s/devops/monitoring/prometheus-rules-values.yaml` prints `0`, and
`docs/CLUSTER.md:5` puts the environment rules in dan-petty/homelab. The alert reports a stuck
pod. This change makes the Service end the stuck Workflow. It adds no alert rule to the product
base.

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
  issue is 15 minutes; 4200 s is 70 minutes. The warning fires first and ends when the Service
  terminates the Workflow and the pod goes away. The issue body's claim that the stall ends it
  before the 15-minute threshold is wrong by arithmetic. -> The change bounds the stuck Workflow;
  it does not silence the first 15 minutes of a stuck pod. A pod that recovers before 70 minutes
  ends with no Service action.
- **A rename touches two source files and two test files.** `git grep -n has_running_pod
  src/ tests/` prints 7 lines in 3 files (the deadline test holds no such name), and the change
  updates all 7. -> The integration group runs `! git grep -n has_running_pod src/ tests/` so no
  old name stays.

## Migration Plan

1. Merge the change. The Service image reaches the cluster through the release and Image Updater.
   No manifest, Secret or stored record changes.
2. After the next managed implement Workflow whose step pod stays `Pending` past
   `roadmap.implement.deadline_stall_seconds`, the Service patches `spec.shutdown: Terminate` and
   `roadmap.devops-cli/stalled` on it, and the report on the item names the stall.
3. Rollback: revert the change and release. No data migration is necessary.

## Open Questions

- What `for:` duration does the cluster rule `KubeContainerWaiting` use? The issue body says 15
  minutes, but the rule lives in dan-petty/homelab (`docs/CLUSTER.md:5`), so this checkout cannot
  show its expression. The arithmetic of this plan holds for any threshold below 4200 s: the
  stall ends the Workflow later than that threshold.
