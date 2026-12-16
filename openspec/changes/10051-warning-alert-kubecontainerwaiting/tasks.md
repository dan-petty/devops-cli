# Tasks

## 1. Mark a Workflow with any Pod node as `has_pod` and check the stall of a Pending pod

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/roadmap/implement/implement_deadline.py`, `tests/k8s/test_k8s_cluster_job_api.py`, `tests/roadmap/implement/test_roadmap_implement_deadline.py`. Changes: `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/roadmap/implement/implement_deadline.py`, `tests/k8s/test_k8s_cluster_job_api.py`, `tests/roadmap/implement/test_roadmap_implement_deadline.py`.

- [ ] 1.1 Replace `test_list_workflows_sets_has_running_pod_only_for_running_pod_nodes` in `tests/k8s/test_k8s_cluster_job_api.py` with `test_list_workflows_sets_has_pod_for_any_pod_node`. The test lists a Workflow `wf-pending` with a Pod node in phase `Pending`, a Workflow `wf-active` with a Running Pod node, and a Workflow `wf-none` with no nodes. It asserts `wf-pending.has_pod is True`, `wf-active.has_pod is True` and `wf-none.has_pod is False`. The test fails on the base because `ClusterJob` holds no `has_pod` attribute.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py -k has_pod`
- [ ] 1.2 Add `test_the_report_of_a_stalled_workflow_with_a_pending_pod` to `tests/roadmap/implement/test_roadmap_implement_deadline.py`, beside `test_the_report_of_a_stalled_workflow_patches_shutdown_and_names_the_silence`. It seeds a Staged item with `seed_staged`, runs `_round`, sets `_created(kube)["status"]` to phase `Running` with `startedAt` at `START` and one node of type `Pod` and phase `Pending`, sets the log to an empty string with `_log(kube, "")`, shifts `now` by `STALL`, runs `_round` again, and asserts `_created(kube)["spec"]["shutdown"] == "Terminate"` and `_created(kube)["metadata"]["annotations"][STALLED] == str(STALL)`. It fails on the base because `has_running_pod` is false for a Pending node, so `manage_deadlines` skips the Workflow.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py -k pending_pod`
- [ ] 1.3 In `src/devops_cli/k8s/cluster_job_api.py`, rename `ClusterJob.has_running_pod` to `has_pod` at line 133 and keep the default `True`. Rename `_workflow_has_running_pod` to `_workflow_has_pod` at line 252, remove the phase condition at line 257 so any node with `type == _POD_NODE` counts, set `has_pod=_workflow_has_pod(status)` in `_listed_workflow` at line 283, and update both docstrings to state a Pod node in any phase. In `src/devops_cli/roadmap/implement/implement_deadline.py` line 201, change the skip to `if job.workflow and not job.has_pod: continue` and update the `manage_deadlines` docstring to say that a Workflow with no Pod node, such as one queued on its item mutex, is left alone. Update the docstring of `test_queued_implement_workflow_waiting_for_mutex_is_not_stalled` to name the requirement `Queued Workflow without a pod node stays`. This deletes `has_running_pod`, `_workflow_has_running_pod` and the old test name.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py -k has_pod`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py -k "pending_pod or queued_implement_workflow"`
  - Verification (regression guard, passes on the base): `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py -k stalled_workflow`

## 2. Integration checks

Kind: other. Reads: `Makefile`, `openspec/changes/10051-warning-alert-kubecontainerwaiting/.openspec.yaml`. Changes: none.

- [ ] 2.1 Run both changed test files.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py tests/roadmap/implement/test_roadmap_implement_deadline.py`
- [ ] 2.2 Check that the old field name is gone from source and tests.
  - Verification: `$ ! git grep -n has_running_pod src/ tests/`
- [ ] 2.3 Run the lint target of the repository.
  - Verification: `$ make lint`
- [ ] 2.4 Validate the change strictly.
  - Verification: `$ uv run devops openspec validate 10051-warning-alert-kubecontainerwaiting --strict`

## Workflow follow-up

- Pending an agent: after the merge, on `origin/main`, run `uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py tests/roadmap/implement/test_roadmap_implement_deadline.py -k "has_pod or pending_pod or queued_implement_workflow"` and post the `N passed` line in one comment on #10051.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
