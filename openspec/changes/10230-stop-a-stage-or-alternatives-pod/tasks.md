# Tasks

## 1. One Pending-pod watch, with the pending time of each row

- [ ] 1.1 Read the merged build of #10053 before any edit: `src/devops_cli/roadmap/implement/implement_deadline.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/implement/implement_submit.py` and `tests/roadmap/implement/test_roadmap_implement_deadline.py`. This plan names the watch `_stop_stuck_pod`, the pending time `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS`, the annotation `CONST_ROADMAP_IMPLEMENT_ANNOTATION_POD_PENDING` and the message `implement_deadline_pod_pending`; where the merged code names them otherwise, use its names in the tasks below and in the 2 rows.
  Verification: `uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py`
- [ ] 1.2 In `src/devops_cli/roadmap/implement/implement_deadline.py`, rename `_stop_stuck_pod` to `stop_pending_pod` and export it in `__all__`, and give it the keyword argument `pending_seconds: int` in place of the constant `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS`. Remove the `is_managed(job)` check from the function, and in `manage_deadlines` call it only when `job.workflow and is_managed(job)`, before the skip `if job.workflow and not job.has_running_pod` (`implement_deadline.py:201-202`), as `stop_pending_pod(api, job, moment, pending_seconds=CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS)`. Keep the guards, the phase set, the patch, the log line and the return of #10053. The docstring names the 3 rows that call the watch (`implement`, `stage`, `alternatives`) and says that the caller passes only the Workflows that the Service made.
  Verification: `uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py`
- [ ] 1.3 Add `CONST_ROADMAP_STAGE_PENDING_POD_SECONDS: Final[int] = 900` and `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS: Final[int] = 900` in `src/devops_cli/config/constants.py` beside the constants of #10053, and name both in the limit table of `tests/roadmap/test_roadmap_limit_classes.py` as `kept`, with the 15-minute hold of `KubePodNotReady` (`docs/guidelines/kubernetes.md:33`) and the interval of their row as the reason.
  Verification: `uv run pytest -n 4 tests/roadmap/test_roadmap_limit_classes.py`

## 2. The stage row stops a stage Workflow whose pod stays Pending

- [ ] 2.1 Write the tests of the requirement in `tests/roadmap/stage/test_roadmap_stage_submit.py`, with the helpers that the file holds (`_listed`, `_hold`, `_check_out`, `kube`, `store`) and `pod(..., namespace="devops", phase="Pending", creation_timestamp=NOW)` in `kube.core.answers["list_namespaced_pod"]` (`tests/support/fakes/kubernetes.py:97,105`). A round runs at `now=NOW + timedelta(seconds=CONST_ROADMAP_STAGE_PENDING_POD_SECONDS)` and the test asserts the patch of the Workflow in `kube.custom_objects.calls`: `body["spec"]["shutdown"] == "Terminate"`, `body["metadata"]["annotations"]["roadmap.devops-cli/pod-pending"] == "900"`, and the log line of the round. Cover the 7 scenarios of `openspec/specs/roadmap-stage/job/spec.md`: the pod at the pending time, the pod 1 second before it, the phase `Unknown`, an ended pod, the Workflow that already has the annotation, a listed stage Workflow with `labels=False` (another repository) and a pod list that fails (`kube.core.fail("list_namespaced_pod", ...)`, `tests/support/fakes/kubernetes.py:363`) with no error from the round. The tests fail before task 2.2.
  Verification: `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_submit.py`
- [ ] 2.2 In `src/devops_cli/roadmap/stage/stage_submit.py`, import `stop_pending_pod` from `devops_cli.roadmap.implement.implement_deadline` and `CONST_ROADMAP_STAGE_PENDING_POD_SECONDS` from `devops_cli.config.constants`; in `run_stage_round`, call `stop_pending_pod(api, job, at.timestamp(), pending_seconds=CONST_ROADMAP_STAGE_PENDING_POD_SECONDS)` for each `job` of `running`, right after `running` (`:396`) and before the read of the round (`:400`). The module docstring names the stop and its pending time.
  Verification: `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_submit.py`

## 3. The alternatives row stops an alternatives Workflow whose pod stays Pending

- [ ] 3.1 Write the tests of the requirement in `tests/roadmap/test_roadmap_alternatives_pod.py`, with `_listed_workflow(name, item, "Running")` (`:122`) held in `cluster.custom_objects.objects[WORKFLOWS]` and `pod(..., namespace="devops", phase="Pending", creation_timestamp=NOW - timedelta(seconds=CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS))` in `cluster.core.answers["list_namespaced_pod"]`. A round runs as `run_alternatives_round(store, repo=REPO, now=NOW)`, and the test asserts the patch in `cluster.custom_objects.calls`: `body["spec"]["shutdown"] == "Terminate"`, `body["metadata"]["annotations"]["roadmap.devops-cli/pod-pending"] == "900"`, and the log line. Cover the 7 scenarios of `openspec/specs/roadmap-alternatives/run/spec.md`: the pod at the pending time, the pod 1 second before it, the phase `Unknown`, an ended pod, the Workflow that already has the annotation, a listed alternatives Workflow with the labels of another repository and a pod list that fails (`cluster.core.fail("list_namespaced_pod", ...)`) with no error from the round. The tests fail before task 3.2.
  Verification: `uv run pytest -n 4 tests/roadmap/test_roadmap_alternatives_pod.py`
- [ ] 3.2 In `src/devops_cli/roadmap/alternatives_submit.py`, import `stop_pending_pod` from `devops_cli.roadmap.implement.implement_deadline` and `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS` from `devops_cli.config.constants`; in `run_alternatives_round`, call `stop_pending_pod(api, job, moment.timestamp(), pending_seconds=CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS)` for each `job` of `held.values()`, right after `held` (`:108`). The module docstring names the stop and its pending time.
  Verification: `uv run pytest -n 4 tests/roadmap/test_roadmap_alternatives_pod.py`

## 4. The admission policy and the checks

- [ ] 4.1 In `tests/k8s/test_k8s_cluster_job.py`, beside the UPDATE cases that the build of #10053 adds to the test of the admission policy expressions (`tests/k8s/test_k8s_cluster_job.py:534`), add an UPDATE of a stage Workflow from `stage_workflow(...)` and of an alternatives Workflow from `alternatives_workflow(...)` (`src/devops_cli/k8s/cluster_job.py:392,271`) that sets `spec.shutdown = "Terminate"` and the annotation `roadmap.devops-cli/pod-pending`, and asserts that the policy expressions of `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml` admit them. No manifest change.
  Verification: `uv run pytest -n 4 tests/k8s/test_k8s_cluster_job.py -k admissionpolicy_workflows`
- [ ] 4.2 The checks of the tree pass.
  Verification: `make lint`
- [ ] 4.3 The test suite passes.
  Verification: `make test`

## 5. The documents

- [ ] 5.1 In `docs/CLUSTER.md`, the bullet **Submit and recovery** of the Stage Jobs section (`:111`) names the stop: the `stage` row stops a stage Workflow whose step pod stays `Pending` or `Unknown` for `CONST_ROADMAP_STAGE_PENDING_POD_SECONDS`, with the annotation `roadmap.devops-cli/pod-pending` of #10053. Item 14 of the list (`:57`), the `alternatives` row, names the same stop for an alternatives Workflow with `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS`.
  Verification: `uv run devops docs check`

## Workflow follow-up

- The `roadmap-intake` Workflow of the Service (`src/devops_cli/roadmap/intake_submit.py:65,96`) has no Pending-pod watch either: the issue names the stage and the alternatives Workflows only, and its query matches no `devops-cli-intake-*` pod.
- Pending an agent: run `uv run devops prometheus query 'count by (pod) (count_over_time(ALERTS{alertname="KubePodNotReady",alertstate="firing",namespace="devops",pod=~"devops-cli-(stage|alternatives)-.*"}[14d]))'` 1 day or more after the release and 14 days or less after it, and post the output in one comment on this item: the result is that the query lists no new `devops-cli-stage-*` or `devops-cli-alternatives-*` pod that stayed Pending for 15 minutes after the release, and a pod that it lists is named with its phase and its time in Pending.
- Pending an agent: run `uv run devops prometheus query 'count by (pod) (count_over_time(ALERTS{alertname="KubePodNotReady",alertstate="firing",namespace="devops",pod=~"devops-cli-intake-.*"}[14d]))'`, post the output in one comment on this item, and file a follow-up issue for a Pending-pod watch of the `roadmap-intake` Workflow when the query lists a pod.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
