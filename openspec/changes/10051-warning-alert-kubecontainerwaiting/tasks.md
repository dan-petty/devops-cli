# Tasks

## 1. Mark a Workflow with any Pod node as `has_pod`, start its stall clock with the pod, and check the stall of a Pending pod

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/roadmap/implement/implement_deadline.py`, `tests/k8s/test_k8s_cluster_job_api.py`, `tests/roadmap/implement/test_roadmap_implement_deadline.py`. Changes: `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/roadmap/implement/implement_deadline.py`, `tests/k8s/test_k8s_cluster_job_api.py`, `tests/roadmap/implement/test_roadmap_implement_deadline.py`.

- [ ] 1.1 Replace `test_list_workflows_sets_has_running_pod_only_for_running_pod_nodes` in `tests/k8s/test_k8s_cluster_job_api.py` with `test_list_workflows_sets_has_pod_for_any_pod_node`. The test lists a Workflow `wf-pending` with a Pod node in phase `Pending` and a `startedAt` time, a Workflow `wf-active` with a Running Pod node, and a Workflow `wf-none` with no nodes. It asserts `wf-pending.has_pod is True`, `wf-active.has_pod is True` and `wf-none.has_pod is False`. It also asserts that `wf-pending.pod_started` equals the `startedAt` time of its node and that `wf-none.pod_started is None`. The test fails on the base because `ClusterJob` holds no `has_pod` attribute.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py -k has_pod`
- [ ] 1.2 Add `test_the_report_of_a_stalled_workflow_with_a_pending_pod` to `tests/roadmap/implement/test_roadmap_implement_deadline.py`, beside `test_the_report_of_a_stalled_workflow_patches_shutdown_and_names_the_silence`. It seeds a Staged item with `seed_staged`, runs `_round`, sets `_created(kube)["status"]` to phase `Running` with `startedAt` at `START` and one node of type `Pod`, phase `Pending` and `startedAt` at `START`, sets the log to an empty string with `_log(kube, "")`, shifts `now` by `STALL`, runs `_round` again, and asserts `_created(kube)["spec"]["shutdown"] == "Terminate"` and `_created(kube)["metadata"]["annotations"][STALLED] == str(STALL)`. It fails on the base because `has_running_pod` is false for a Pending node, so `manage_deadlines` skips the Workflow.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py -k pending_pod`
- [ ] 1.3 Add `test_a_workflow_queued_past_the_stall_time_is_not_stalled_when_its_pod_starts` to the same file. It seeds a Staged item, runs `_round`, sets the status to phase `Running` with no nodes and a mutex wait (as in `test_queued_implement_workflow_waiting_for_mutex_is_not_stalled`), shifts `now` by `STALL + 600`, and runs `_round`. It then adds one Pod node in phase `Pending` with `startedAt` at the new time, sets the log to an empty string, and runs `_round`. It asserts that `spec` has no `shutdown` and that `STALLED` is not an annotation (the silence from `progress-at` is `STALL + 600`, and the new clock gives 0). It shifts `now` by `STALL`, runs `_round`, and asserts `spec.shutdown == "Terminate"` and `annotations[STALLED] == str(STALL)`. It fails on the first assertion once task 1.5 makes the Pending node count and `_watch` still reads `progress-at` alone.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py -k queued_past_the_stall_time`
- [ ] 1.4 In `test_queued_implement_workflow_waiting_for_mutex_is_not_stalled`, add an assertion that `has_pod` is false for the Workflow: `assert not any(job.has_pod for job in ClusterJobs().list_workflows(LABELS))` (`ClusterJobs` and `LABELS` are in the file; `_manage` at line 152 uses them). Update its docstring to name the requirement `Queued Workflow without a pod node stays`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py -k queued_implement_workflow`
- [ ] 1.5 In `src/devops_cli/k8s/cluster_job_api.py`, rename `ClusterJob.has_running_pod` to `has_pod` at line 133 and keep the default `True`. Add `pod_started: datetime | None = None` after it. Rename `_workflow_has_running_pod` to `_workflow_has_pod` at line 252, remove the phase condition so any node with `type == _POD_NODE` counts, and add a function that returns the latest `startedAt` of the Pod nodes or `None`. In `_listed_workflow` (line 283) set `has_pod=_workflow_has_pod(status)` and `pod_started=` that time. Update both docstrings to state a Pod node in any phase. In `src/devops_cli/roadmap/implement/implement_deadline.py`, change the skip at line 201 to `if job.workflow and not job.has_pod: continue`. In `_watch` (lines 172-174) take `last` as the later of the `progress-at` time and `job.pod_started` for a Workflow. Update the docstrings of `manage_deadlines` (line 192, "no running step pod") and of `_watch` to say that a Workflow with no Pod node, such as one queued on its item mutex, is left alone, and that the silence of a Workflow counts from its newest Pod node. This deletes `has_running_pod`, `_workflow_has_running_pod` and the old test name.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py -k has_pod`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py -k "pending_pod or queued"`
  - Verification (regression guard, passes on the base): `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py -k stalled_workflow`

## 2. Delete the pods of an ended Workflow and fix the documents that this changes

Kind: other. Reads: `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `docs/CLUSTER.md`. Changes: `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `docs/CLUSTER.md`.

- [ ] 2.1 In `k8s/devops/workflowtemplate-roadmap-implement.yaml`, change `podGC` (lines 59-60) to `strategy: OnWorkflowCompletion` with `deleteDelayDuration: 10m`. Replace the comment at lines 54-55 ("terminates it while a step pod runs") with a comment that says the Service extends the deadline on log progress and terminates a Workflow whose newest step pod is silent for the stall time, and that `podGC` removes the pods of an ended Workflow after 10 minutes so the Service can read them first (#10051).
  - Verification: `$ uv run pre-commit run argo-lint --all-files --hook-stage manual`
  - Verification: `$ uv run pre-commit run kubeconform --all-files --hook-stage manual`
- [ ] 2.2 In `docs/CLUSTER.md` line 93 (Implement Workflows), replace "patches `spec.shutdown: Terminate` on a stall only once a step pod is running (`implement_deadline.py`)" with text that says the Service patches `spec.shutdown: Terminate` on a stall once a step pod node exists, counts the silence from the later of the last log progress and the start of the newest pod node, and that `podGC` `OnWorkflowCompletion` with a delay of 10 minutes deletes the pods of an ended Workflow, a Failed one included.
  - Verification: `$ ! grep -n "only once a step pod is running" docs/CLUSTER.md`
  - Verification: `$ ! grep -n "while a step pod runs" k8s/devops/workflowtemplate-roadmap-implement.yaml`
  - Verification: `$ uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: `Makefile`, `openspec/changes/10051-warning-alert-kubecontainerwaiting/.openspec.yaml`. Changes: none.

- [ ] 3.1 Run both changed test files.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py tests/roadmap/implement/test_roadmap_implement_deadline.py`
- [ ] 3.2 Check that the old field name is gone from source and tests.
  - Verification: `$ ! git grep -n has_running_pod src/ tests/`
- [ ] 3.3 Run the lint target of the repository.
  - Verification: `$ make lint`
- [ ] 3.4 Validate the change strictly.
  - Verification: `$ uv run devops openspec validate 10051-warning-alert-kubecontainerwaiting --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10051-warning-alert-kubecontainerwaiting` after every task is ticked and the checks pass.
- Pending an agent: after the merge, on `origin/main`, run `uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py tests/roadmap/implement/test_roadmap_implement_deadline.py -k "has_pod or pending_pod or queued"` and post the `N passed` line in one comment on #10051.
- Pending an agent: live check after the release and the Argo CD sync. This check fails if the problem returns. On the base the first command prints 2 pods (2026-12-16). Find a managed implement Workflow that ended `Failed` 15 minutes or more ago and made after the sync. Run `kubectl -n devops get pods -l app.kubernetes.io/component=roadmap-implement --field-selector=status.phase=Failed --no-headers` and expect no pod of that Workflow. Run `uv run devops prometheus query 'ALERTS{alertname="KubeContainerWaiting",alertstate="firing",namespace="devops"}'` and expect no series for it. If the first pod waits in `Pending`, also expect its Workflow to carry `roadmap.devops-cli/stalled` and `spec.shutdown: Terminate` after 4200 s, no sooner. Post the result in one comment on #10051. If a pod stays, reopen the item with the pod name and the `podGC` of the stored Workflow (`kubectl -n devops get workflow <name> -o jsonpath='{.status.storedWorkflowTemplateSpec.podGC}'`).
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
