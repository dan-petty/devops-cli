# Proposal: #10051

## Why

The warning alert `KubeContainerWaiting` stayed active for 86 minutes for pod
`devops-cli-implement-homelab-1335-38cb19-prepare-2628450268` in namespace `devops`, container
`main`, reason `PodInitializing` (#10051). A container in `PodInitializing` is a pod in phase
`Pending` that writes no log line.

The Service leaves this Workflow alone. The deadline manager skips each Workflow that has no Pod
node in phase `Running` (`src/devops_cli/roadmap/implement/implement_deadline.py:201`), and
`_workflow_has_running_pod` counts only nodes of phase `Running`
(`src/devops_cli/k8s/cluster_job_api.py:252-259`). A Workflow whose `prepare` pod stays `Pending`
has a Pod node, so the Workflow has started, but the skip gives it no stall stop. It can wait
until the WorkflowTemplate deadline of 14400 s
(`k8s/devops/workflowtemplate-roadmap-implement.yaml:56`).

The stall time is `roadmap.implement.deadline_stall_seconds`, 4200 s by default
(`src/devops_cli/config/defaults.py:1139`). The issue body says the stall ends the Workflow "before
the warning alert reaches the 15 min ticket threshold". That arithmetic is wrong: 4200 s is 70
minutes, above 900 s. The stall ends a Workflow whose pod stays `Pending` at about 70 minutes in
place of 14400 s (4 hours); the warning alert still fires at its own threshold while the pod stays
`Pending`.

The stop alone does not end the alert. WorkflowTemplate `roadmap-implement` sets
`podGC.strategy: OnWorkflowSuccess` and `ttlStrategy.secondsAfterCompletion: 86400`
(`k8s/devops/workflowtemplate-roadmap-implement.yaml:57-60`). So a `Failed` or terminated Workflow
keeps its pods for up to 24 hours. The pod keeps its container status `PodInitializing`, and the
alert keeps firing. Live proof (read-only, 2026-12-16): the query
`ALERTS{alertname="KubeContainerWaiting",alertstate="firing"}` shows the pods
`devops-cli-implement-devops-cli-9743-a5851b-prepare-2599992253` and
`devops-cli-implement-github-workflows-269-db0ddc-prepare-2484859302`. Both pods are in phase
`Failed` with reason `DeadlineExceeded`, and their Workflows are `Failed`. The Workflow
`...-9743-a5851b` ran from 15:57:52 to 19:58:12 (14400 s), because the skip gave it no stall stop.

The cause of those 2 pods is fixed. The projected volume `config` named ConfigMap
`devops-cli-overrides`, which does not exist, so the kubelet logged `object "devops"/"devops-cli-overrides"
not registered`, the pod condition `PodReadyToStartContainers` stayed `False` with reason
`PodSandboxNotReady`, and the init container read `ContainerStatusUnknown` (exit 137, "The container
could not be located when the pod was terminated"). The template now names
`devops-cli-config-overrides` (#10167, commit `c53a37b07`, on `main`), and the 3 newest Workflows
ended `Succeeded`. No follow-up issue is necessary for that cause. Any other pod that cannot start,
such as a pod with a missing ConfigMap or a failed image pull, shows the same state, so the
bound below stays useful.

## What Changes

- **`ClusterJob.has_pod`.** Rename the field `has_running_pod` to `has_pod`
  (`src/devops_cli/k8s/cluster_job_api.py:133`). Rename `_workflow_has_running_pod` to
  `_workflow_has_pod`, drop its phase test, and let it return true when the Workflow has a Pod node
  in any phase, including `Pending` (`:252-259`). `_listed_workflow` sets `has_pod` from it
  (`:283`).
- **Skip only a Workflow with no Pod node.** `manage_deadlines` keeps the skip only when
  `job.workflow` is true and `job.has_pod` is false (`implement_deadline.py:201`). A Workflow with
  no nodes, such as one queued on its item mutex or the `agent` semaphore, stays unpatched. A
  Workflow with a `Pending` pod node runs the stall check.
- **A stall clock that starts with the pod.** `ClusterJob` gets a field `pod_started`: the
  `startedAt` time of the newest Pod node, or `None` without a Pod node. `_watch` counts the silence
  from the later of `roadmap.devops-cli/progress-at` and `pod_started`
  (`implement_deadline.py:172-174`). Without this, a Workflow that waited 4200 s or more on its item
  mutex or the `agent` semaphore has a silence of 4200 s or more when its first pod node appears
  (`progress-at` is written only at creation, `src/devops_cli/k8s/cluster_job.py:404`, and on a
  changed log, `implement_deadline.py:138`), and the first round would terminate it.
- **Delete the pods of an ended Workflow.** In WorkflowTemplate `roadmap-implement`, set
  `podGC.strategy: OnWorkflowCompletion` and `podGC.deleteDelayDuration: 10m`
  (`k8s/devops/workflowtemplate-roadmap-implement.yaml:59-60`). Argo deletes each Pod node that has
  ended, in any Workflow end phase, 10 minutes after the Workflow ends. The alert for a `Failed`
  Workflow ends for that reason: the pod is gone.
- **Tests.** Replace `test_list_workflows_sets_has_running_pod_only_for_running_pod_nodes` with
  `test_list_workflows_sets_has_pod_for_any_pod_node` in
  `tests/k8s/test_k8s_cluster_job_api.py`. Add
  `test_the_report_of_a_stalled_workflow_with_a_pending_pod` and
  `test_a_workflow_queued_past_the_stall_time_is_not_stalled_when_its_pod_starts` to
  `tests/roadmap/implement/test_roadmap_implement_deadline.py`. Keep
  `test_queued_implement_workflow_waiting_for_mutex_is_not_stalled`, update its requirement name and
  make it assert `has_pod` false too.
- **The alert rule.** The rule `KubeContainerWaiting` is not in the product base:
  `grep -c KubeContainerWaiting k8s/devops/monitoring/prometheus-rules-values.yaml` prints `0`,
  and `docs/CLUSTER.md:5` puts the environment rules in dan-petty/homelab. That repository keeps
  the rule: it reports a real stuck pod. This change fixes the Service, not the alert.
- **Documents.** 4 places become wrong and change in this pull request. `docs/CLUSTER.md:93` says
  the Service patches `spec.shutdown: Terminate` on a stall "only once a step pod is running". The
  comment at `k8s/devops/workflowtemplate-roadmap-implement.yaml:54-55` says the Service "terminates
  it while a step pod runs". The docstring of `manage_deadlines` says "no running step pod"
  (`implement_deadline.py:192`). The spec requirement at
  `openspec/specs/roadmap-implement-job/deadline/spec.md:186-193` changes through the spec delta.
  The search `grep -rn "step pod\|pod runs" docs/ k8s/ openspec/specs` finds no other claim about
  this skip. `git grep -n has_running_pod docs/` exits 1 (0 lines).

The change alters the behavior of the Service, which a consumer observes, so it carries a spec
delta. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/deadline`: renames the queued-Workflow requirement to the skip for a
  Workflow with no Pod node, adds the `has_pod` value for a `Pending` Pod node, and adds the stall
  of a Workflow whose pod stays `Pending` for `roadmap.implement.deadline_stall_seconds`.

## Impact

- Changed source: `src/devops_cli/k8s/cluster_job_api.py`,
  `src/devops_cli/roadmap/implement/implement_deadline.py`.
- Changed manifest: `k8s/devops/workflowtemplate-roadmap-implement.yaml` (`podGC` and one comment).
- Changed document: `docs/CLUSTER.md`.
- Changed tests: `tests/k8s/test_k8s_cluster_job_api.py`,
  `tests/roadmap/implement/test_roadmap_implement_deadline.py`.
- A managed implement Workflow whose step pod stays `Pending` gets `spec.shutdown: Terminate` and
  the annotation `roadmap.devops-cli/stalled` when its silence reaches
  `roadmap.implement.deadline_stall_seconds` (default 4200 s), counted from the later of
  `roadmap.devops-cli/progress-at` and the start of its newest Pod node. Before this change it ran
  until the WorkflowTemplate `activeDeadlineSeconds: 14400`.
- A managed implement Workflow with no Pod node gets no patch, as before.
- The alert `KubeContainerWaiting` still fires while a pod waits longer than its rule allows. It
  ends when the Service terminates the Workflow and, 10 minutes after the Workflow ends, Argo
  deletes the pod (the new `podGC`). The alert for a stuck pod then lasts about the stall time (70
  minutes) plus 10 minutes, not up to 24 hours.
- Loss: the pods of a `Failed` or terminated implement Workflow vanish 10 minutes after the end.
  `kubectl describe pod`, `kubectl logs` and the pod events of such a pod are no longer
  available after that time. The Workflow object stays 24 hours with the node messages and exit
  codes, and the Service reads the pod log and the pod end in the round that sees the end
  (`implement_submit.py:426-427`; a refused read gives an empty log and an empty end).
- No setting, command, message or dependency changes. No other repository changes.

## Feasibility

- The skip is confirmed in this tree. `src/devops_cli/roadmap/implement/implement_deadline.py:201`
  reads `if job.workflow and not job.has_running_pod: continue`.
- The phase filter is confirmed in this tree. `src/devops_cli/k8s/cluster_job_api.py:252-259`
  defines `_workflow_has_running_pod` and requires `str(node.get("phase") or "") == "Running"`.
- The premise that a `Pending` Pod node gives `has_running_pod` false is confirmed by running
  `uv run pytest -n 0 tests/k8s/test_k8s_cluster_job_api.py -k has_running_pod` on this checkout
  (`1 passed`): the test at `tests/k8s/test_k8s_cluster_job_api.py:977-1005` builds
  `wf-queued` with `{"type": "Pod", "phase": "Pending"}` and asserts `has_running_pod is False`.
- The premise that the mutex-wait Workflow has no nodes is confirmed by
  `tests/roadmap/implement/test_roadmap_implement_deadline.py:587-609` (`nodes: {}` with
  `synchronization.mutex.waiting`). The two tests
  `test_queued_implement_workflow_waiting_for_mutex_is_not_stalled` and
  `test_the_report_of_a_stalled_workflow_patches_shutdown_and_names_the_silence` pass on this
  checkout (`2 passed` with `-k "queued or stalled_workflow"`).
- The stall, extension and ceiling defaults are confirmed at
  `src/devops_cli/config/defaults.py:1139-1141`: 4200, 5400 and 14400.
- The Workflow deadline is confirmed at `k8s/devops/workflowtemplate-roadmap-implement.yaml:56`
  (`activeDeadlineSeconds: 14400`) and the `prepare` container template at `:112`.
- The rule location is confirmed: `grep -c KubeContainerWaiting
  k8s/devops/monitoring/prometheus-rules-values.yaml` prints `0`, and `docs/CLUSTER.md:5` says the
  environment of the homelab cluster lives only in dan-petty/homelab.
- The pod phase of a container in `PodInitializing` is `Pending`: the Kubernetes pod lifecycle
documentation states that a pod whose containers have not started is in phase `Pending`
(https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-phase), and an Argo node of
a pod holds that phase (`tests/k8s/test_k8s_cluster_job_api.py:977-1005` builds a Pod node with a
phase). `docs/CLUSTER.md:32` notes that the `agent` init container reads as `PodInitializing` while
it runs.
- The set of references is counted: `git grep -n has_running_pod src/ tests/` prints 7 lines in 3
  files (3 in `cluster_job_api.py`, 1 in `implement_deadline.py`, 3 in the cluster-job test), and
  this change renames or replaces all 7. `git grep -n has_running_pod docs/` exits 1 (0 lines).
- The podGC options are confirmed in Argo v4.1.7, the controller version in the cluster
  (`quay.io/argoproj/workflow-controller:v4.1.7`): `docs/fields.md` lists `strategy`
  (`OnPodCompletion`, `OnPodSuccess`, `OnWorkflowCompletion`, `OnWorkflowSuccess`),
  `labelSelector` and `deleteDelayDuration`. `workflow/controller/pod_cleanup.go` queues each pod
  whose node is fulfilled with its task result synced, and `workflow/controller/pod/cleanup.go`
  (`determinePodCleanupAction`) returns `deletePod` for `OnWorkflowCompletion` when the Workflow
  phase is completed. The node of the stuck pod is `Failed` with `taskResultSynced: true`. A Pending
  node is not fulfilled, so the delete waits for the end of the Workflow.
- The stall clock is confirmed in this tree: `_watch` reads `last` from the annotation
  `progress-at` (`implement_deadline.py:172`) and `silence = int(moment - last)` (`:174`);
  `implement_workflow` writes `progress-at` once, at creation (`cluster_job.py:404`). Argo sets
  `startedAt` of a new node when it creates it, in `initializeNode`
  (`workflow/controller/operator.go`).
- Live check of the failure, before this change: `kubectl -n devops get pods -l
  app.kubernetes.io/component=roadmap-implement --field-selector=status.phase=Failed --no-headers`
  prints the 2 pods named above (2026-12-16).
- Plan tool versions: `devops-cli 0.370.5`, `openspec 2.4.1`, `Python 3.15.3`, on commit
  `dd26b0bf1`.

## Existing Tool Considered

The alternatives check in the issue body (2026-12-15) records the verdict `none`. It names the
packages robusta, kubernetes, kr8s, kubernetes-asyncio, k8s and the tool kube-janitor, and 10
searches. None finds or clears a Workflow whose step pod stays `Pending` in the Service's deadline
check. Kubernetes itself bounds a Workflow through `activeDeadlineSeconds`, but it has no
progress-based stall stop; the missing piece is the skip at
`src/devops_cli/roadmap/implement/implement_deadline.py:201` that the Service applies before its
existing stall check.

This change builds no new tool. It edits 2 source files, 2 test files, 1 manifest and 1 document:
one field rename, one new field, one phase filter removed, one condition changed, one `podGC`
setting changed and one test replaced. Argo Workflows already offers the delete (`podGC`,
`deleteDelayDuration`), so no cleanup code is written. The written cost in the issue body is about
5,000 tokens and 20 minutes; the 2 new tests and the manifest change add about 3,000 tokens and 15
minutes. It adds no dependency, command or separate code to
keep. It deletes the field `ClusterJob.has_running_pod`, the function
`_workflow_has_running_pod` with its phase filter, and the test
`test_list_workflows_sets_has_running_pod_only_for_running_pod_nodes`.
