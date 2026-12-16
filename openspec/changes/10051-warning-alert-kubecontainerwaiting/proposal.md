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
- **Tests.** Replace `test_list_workflows_sets_has_running_pod_only_for_running_pod_nodes` with
  `test_list_workflows_sets_has_pod_for_any_pod_node` in
  `tests/k8s/test_k8s_cluster_job_api.py`. Add
  `test_the_report_of_a_stalled_workflow_with_a_pending_pod` to
  `tests/roadmap/implement/test_roadmap_implement_deadline.py`. Keep
  `test_queued_implement_workflow_waiting_for_mutex_is_not_stalled` and update its requirement
  name.
- **The alert rule.** The rule `KubeContainerWaiting` is not in the product base:
  `grep -c KubeContainerWaiting k8s/devops/monitoring/prometheus-rules-values.yaml` prints `0`,
  and `docs/CLUSTER.md:5` puts the environment rules in dan-petty/homelab. That repository keeps
  the rule: it reports a real stuck pod. This change fixes the Service, not the alert.
- **Documents.** None. No document states `has_running_pod` or the Workflow skip:
  `git grep -n has_running_pod docs/` and `git grep -n "Pod node" docs/` each exit 1 (0 lines).
  `docs/CLUSTER.md:96` describes the Job deadline and the stall settings that stay unchanged.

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
- Changed tests: `tests/k8s/test_k8s_cluster_job_api.py`,
  `tests/roadmap/implement/test_roadmap_implement_deadline.py`.
- A managed implement Workflow whose step pod stays `Pending` gets `spec.shutdown: Terminate` and
  the annotation `roadmap.devops-cli/stalled` when its silence from `roadmap.devops-cli/progress-at`
  reaches `roadmap.implement.deadline_stall_seconds` (default 4200 s). Before this change it ran
  until the WorkflowTemplate `activeDeadlineSeconds: 14400`.
- A managed implement Workflow with no Pod node gets no patch, as before.
- The alert `KubeContainerWaiting` still fires while a pod waits longer than its rule allows. It
  ends when the Service terminates the Workflow and Argo deletes the pod.
- No manifest, setting, command, message, dependency or document changes. No other repository
  changes.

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

This change builds no new tool. It edits 2 source files and 2 test files: one field rename, one
phase filter removed, one condition changed and one test replaced. The written cost in the issue
body is about 5,000 tokens and 20 minutes. It adds no dependency, command or separate code to
keep. It deletes the field `ClusterJob.has_running_pod`, the function
`_workflow_has_running_pod` with its phase filter, and the test
`test_list_workflows_sets_has_running_pod_only_for_running_pod_nodes`.
