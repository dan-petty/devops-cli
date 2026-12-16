# Tasks

## 1. The pod snapshot carries the creation time

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_job_api.py:151-155,183-195`, `tests/support/fakes/kubernetes.py:97-165`. Changes: `tests/k8s/test_k8s_cluster_job_api.py`, `src/devops_cli/k8s/cluster_job_api.py`.

- [ ] 1.1 Write failing tests first. On the base, `JobPodSnapshot` has no attribute `created`.
  - In `tests/k8s/test_k8s_cluster_job_api.py`, use the `kube` fixture and `pod()` of `tests/support/fakes/kubernetes.py`. Set `kube.core.answers["list_namespaced_pod"] = [pod("wf-1-prepare-1234", namespace="devops", phase="Pending", creation_timestamp=START)]` with `START` a fixed time. Assert that `ClusterJobs().job_pods("wf-1", workflow=True)` gives one snapshot with `phase == "Pending"` and `created == START`. Name the test `test_job_pods_gives_the_creation_time_of_the_pod`.
  - Add `test_job_pods_gives_no_creation_time_when_the_pod_has_none`: put a `kubernetes.client.V1Pod(metadata=V1ObjectMeta(name="wf-1"))` in the answer and assert that the snapshot has `created is None`. `pod()` replaces a missing creation time with `NOW`, so build this pod directly.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py -k "creation_time"` (fails before 1.2, passes after)
- [ ] 1.2 Add `created: datetime | None = None` to `JobPodSnapshot` (`src/devops_cli/k8s/cluster_job_api.py:151-155`) after `end`. In `_pod_snapshot` (`:183-195`), read `getattr(getattr(pod_obj, "metadata", None), "creation_timestamp", None)` once and pass it to both returns of `JobPodSnapshot`. Import `datetime` if the module does not import it at the top.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py`
  - Verification (regression guard, passes on the base): `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py`

## 2. The Service stops a Workflow whose pod stays Pending or Unknown, and names the stop in the report

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_deadline.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/k8s/cluster_job_api.py:151-155,287-289,639-666,738-748`, `src/devops_cli/config/constants.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/failure.py:449-467`, `src/devops_cli/roadmap/stop_clear.py`, `tests/roadmap/implement/test_roadmap_implement_deadline.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/support/fakes/kubernetes.py`. Changes: `tests/roadmap/implement/test_roadmap_implement_deadline.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/implement/implement_deadline.py`, `src/devops_cli/roadmap/implement/implement_submit.py`.

- [ ] 2.1 Write failing tests first. On the base, the watch has no stop for a pod in phase `Pending` or `Unknown`, and the report has no message for it. Use the fixtures and helpers of `tests/roadmap/implement/test_roadmap_implement_deadline.py` (`store`, `staged_repo`, `kube`, `now`, `api`, `no_continuation`, `_round`, `_created`, `seed_staged`, `pod`).
  - A round creates the implement Workflow. Read its name from `_created(kube)["metadata"]["name"]`. Set its status to `{"phase": "Running", "nodes": {}}` (no Pod node in phase `Running`) and set `kube.core.answers["list_namespaced_pod"] = [pod(f"{name}-prepare-2628450268", namespace="devops", phase="Pending", creation_timestamp=START)]`. After `now.shift(600)` and `_round`, assert `_created(kube)["spec"]["shutdown"] == "Terminate"`, `_created(kube)["metadata"]["annotations"]["roadmap.devops-cli/pod-pending"] == "600"`, and a `caplog` line with the Workflow name, `Pending` and `600`. Name the test `test_a_pending_pod_of_the_pending_time_stops_the_workflow`.
  - Shift 599 s after the same setup: assert no `shutdown` in the Workflow spec and no `roadmap.devops-cli/pod-pending` annotation.
  - A pod in phase `Unknown` created at `START`, at 600 s: assert `shutdown == "Terminate"` and the annotation.
  - Run a second round 60 s after a stop: assert the annotation stays `600` and `patch_workflow` is not called again (the annotation is in the Workflow from the first patch).
  - Remove `roadmap.devops-cli/progress-at` from the created Workflow, with the same Pending pod at 600 s: assert no `shutdown`.
  - Set `kube.core.answers["list_namespaced_pod"] = api_exception(500, "Internal Server Error")`: assert `_round` raises no error and the Workflow has no `shutdown`.
  - A Workflow with only a Succeeded Pod node in its status and the default fake pod: assert no `shutdown`.
  - Report: after a stop, set the Workflow status to `{"phase": "Failed", "nodes": {}}`. With `no_continuation`, run a round. Assert the comment of the item holds the text of `MESSAGES.roadmap.implement_job_report_pod_pending` with `600`, the item is Blocked, `item.job_record[ImplementRecordKey.STOPPED] == "job"` and `ImplementRecordKey.FAILURE == "ci_infra"`, and the next round creates no Workflow. Name the test `test_a_stopped_pending_workflow_is_reported_and_blocks_the_item`.
  - Every pending-pod case sets `creation_timestamp` on the fake pod: `pod()` else uses `NOW`, which is far from `START`, so the pod would look older than 600 s at the first round.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py -k "pending_pod or unknown_pod or pending_workflow"` (fails before 2.2-2.4, passes after)
- [ ] 2.2 Add to `src/devops_cli/config/constants.py`, beside `CONST_ROADMAP_IMPLEMENT_ANNOTATION_STALLED` (`:4445`): `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS: Final[int] = 600` and `CONST_ROADMAP_IMPLEMENT_ANNOTATION_POD_PENDING: Final[str] = "roadmap.devops-cli/pod-pending"`. Add an entry for `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS` to the `LIMITS` table of `tests/roadmap/test_roadmap_limit_classes.py` with the class `kept` and the reason: the hold of `KubePodNotReady` is 15 minutes, and the implement row runs at most every 7 minutes plus a tick of 151 s, so the Service stops at the round after 10 minutes.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_limit_classes.py`
- [ ] 2.3 Add the 2 messages to `RoadmapMessages` in `src/devops_cli/lang/en/messages.py`, beside `implement_deadline_stalled` and `implement_job_report_stalled`.
  - `implement_deadline_pod_pending`: `The pod of Workflow {job} stayed in phase {phase} for {seconds} seconds. The Service stopped the Workflow.`
  - `implement_job_report_pod_pending`: `\n\nThe pod of the Workflow stayed in phase Pending or Unknown for {seconds} seconds, so the Service stopped the Workflow.`
  - Verification (regression guard, passes on the base): `$ uv run pytest -n 4 tests/lang/test_language_catalogs.py`
- [ ] 2.4 Add the watch to `src/devops_cli/roadmap/implement/implement_deadline.py`.
  - Add `_STUCK_POD_PHASES: Final[frozenset[str]] = frozenset({"Pending", "Unknown"})` and `_stop_stuck_pod(api: ClusterJobs, job: ClusterJob, moment: float) -> None`. The function returns at once unless `job.workflow`, `job.state is JobState.RUNNING`, `is_managed(job)`, and `CONST_ROADMAP_IMPLEMENT_ANNOTATION_POD_PENDING not in job.annotations`. It calls `api.job_pods(job.name, workflow=True)` inside `try`/`except ClusterJobError: return`. For the first pod with `pod.phase in _STUCK_POD_PHASES` and `pod.created is not None`, it computes `seconds = int(moment - pod.created.timestamp())`. When `seconds >= CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS`, it calls `api.patch_workflow(job.name, shutdown="Terminate", annotations={CONST_ROADMAP_IMPLEMENT_ANNOTATION_POD_PENDING: str(seconds)})`, logs `MESSAGES.roadmap.implement_deadline_pod_pending.format(job=job.name, phase=pod.phase, seconds=seconds)`, and returns.
  - In `manage_deadlines`, call `_stop_stuck_pod(api, job, moment)` before the `if job.workflow and not job.has_running_pod: continue` at `:201-202`. The queued Workflow with no pod still gets no patch (`#3105`).
  - Update the module docstring (add a paragraph: the watch also stops a Workflow whose pod stays in phase `Pending` or `Unknown` for `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS`; this stop is not a change of the deadline, so it has no `implement.deadline` span) and the docstring of `manage_deadlines` (`:190-197`): it lists the stop of a Workflow whose pod stays in phase `Pending` or `Unknown`, and the queued Workflow with no step pod is still left alone. Add the imports of the new constants.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py tests/roadmap/test_roadmap_limit_classes.py`
- [ ] 2.5 Add the report of the stop to `src/devops_cli/roadmap/implement/implement_submit.py`.
  - In `_comment` (`:326-364`), add the keyword `pending: str | None = None` and, after the `stall` line, `if pending: body += texts.implement_job_report_pod_pending.format(seconds=pending)`. Put it before the `evicted` line; keep the order of the present lines for a stall.
  - In `_report` (`:435`), add `pending = ended.annotations.get(CONST_ROADMAP_IMPLEMENT_ANNOTATION_POD_PENDING) if ended else None` beside `stall`, and pass `pending=pending` to the `_comment` call at `:447-456`.
  - Do not change `_failure_of`, the stop write at `:474-487` or the clear rules: the class of a stop with no log and no pod end stays `ci_infra`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_deadline.py`
- [ ] 2.6 Regenerate the documents after the 2 message changes.
  - Verification: `$ uv run devops docs generate && uv run devops docs check` (a regression guard: the 2 messages are not in a generated document, so the command passes on the base too)

## 3. The Workflow admission policy admits the pod-pending annotation

Kind: manifests. Reads: `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml`, `tests/k8s/test_k8s_cluster_job.py:534-650`, `docs/CLUSTER.md:92`. Changes: `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml`, `tests/k8s/test_k8s_cluster_job.py`.

- [ ] 3.1 In `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml`, add `"roadmap.devops-cli/pod-pending"` to the annotation allow lists at `:65` and `:68` and to the message at `:69`. Keep the 3 present annotation names and the rules for `spec.activeDeadlineSeconds` and `spec.shutdown: Terminate`.
  - Verification: `$ uv run devops k8s lint k8s/devops` (regression guard, passes on the base)
- [ ] 3.2 In `tests/k8s/test_k8s_cluster_job.py:534`, add an admitted UPDATE case: copy the created Workflow, set `spec.shutdown = "Terminate"` and `metadata.annotations["roadmap.devops-cli/pod-pending"] = "600"`, and assert that the `roadmap-service-workflows` CEL policy admits it. The existing denial case for `roadmap.devops-cli/branch` stays.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job.py -k admissionpolicy_workflows` (the new case fails before 3.1, passes after)
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 4. The implement WorkflowTemplate deletes each step pod when the step completes

Kind: manifests. Reads: `k8s/devops/workflowtemplate-roadmap-implement.yaml:1-15,56-60`, `k8s/README.md:79`. Changes: `k8s/devops/workflowtemplate-roadmap-implement.yaml`.

- [ ] 4.1 In `k8s/devops/workflowtemplate-roadmap-implement.yaml:59-60`, set `spec.podGC.strategy: OnPodCompletion` and add `deleteDelayDuration: 10m` under `podGC`. Keep `volumeClaimGC`, `ttlStrategy.secondsAfterCompletion: 86400` and `activeDeadlineSeconds: 14400`. In the header comment (`:8-9`), say that Argo deletes each step pod 10 minutes after the step completes, so a failed step pod stays below the 15-minute hold of `KubePodNotReady` and the report reads its log.
  - Verification: `$ uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "WorkflowTemplate" and .metadata.name == "roadmap-implement") | select(.spec.podGC.strategy == "OnPodCompletion" and .spec.podGC.deleteDelayDuration == "10m") | .metadata.name'` (prints `roadmap-implement`; on the base it prints nothing and exits 1)
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
  - Verification (regression guard, passes on the base): `$ uv run devops k8s lint k8s/devops`

## 5. Document the pod GC, the pod-pending stop and the annotation

Kind: documents. Reads: `docs/CLUSTER.md:70,90-96`, `docs/guidelines/kubernetes.md:33`, `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`. Changes: `docs/CLUSTER.md`.

- [ ] 5.1 Update the Workflow admission policy bullet (`docs/CLUSTER.md:92`): add `roadmap.devops-cli/pod-pending` to the annotations that an UPDATE by `roadmap-service` may set beside `progress`, `progress-at` and `stalled`.
  - Verification: `$ grep -q "roadmap.devops-cli/pod-pending" docs/CLUSTER.md` (fails on the base)
- [ ] 5.2 Update the Implement Workflows bullet (`docs/CLUSTER.md:93`): the template sets `podGC.strategy: OnPodCompletion` with `deleteDelayDuration: 10m`, so a completed step pod goes 10 minutes after the step completes and stays not ready below the 15-minute hold of `KubePodNotReady`. The Service stops a Workflow whose pod is in phase `Pending` or `Unknown` and was created 600 s or more before a round: it patches `spec.shutdown: Terminate`, sets `roadmap.devops-cli/pod-pending` to the seconds, logs the stop, and the comment of the item names the seconds. Name the 2 new messages and `_stop_stuck_pod`.
  - Verification: `$ grep -q "OnPodCompletion" docs/CLUSTER.md && grep -q "_stop_stuck_pod" docs/CLUSTER.md` (fails on the base)
- [ ] 5.3 Update the Deadline bullet (`docs/CLUSTER.md:96`): add the pod-pending stop to the list of what the watch of the round does, with the 600 s and the annotation. Keep the 7 minutes and the 151 s tick.
  - Verification (regression guard, passes on the base): `$ uv run devops docs check`

## 6. Integration checks

Kind: other. Reads: `Makefile`, `openspec/changes/10053-warning-alert-kubepodnotready/.openspec.yaml`. Changes: none.

- [ ] 6.1 Run the targeted tests.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py tests/k8s/test_k8s_cluster_job.py tests/roadmap/implement/test_roadmap_implement_deadline.py tests/roadmap/test_roadmap_limit_classes.py tests/lang/test_language_catalogs.py`
- [ ] 6.2 Run the manifest validators.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files && uv run devops k8s lint k8s/devops && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [ ] 6.3 Run the lint target of the repository.
  - Verification: `$ make lint`
- [ ] 6.4 Run the test suite with the coverage floor.
  - Verification: `$ make test`
- [ ] 6.5 Prove that the change folder is valid. Both commands are regression guards: they pass on the base too.
  - Verification (regression guard): `$ uv run devops docs check && openspec validate 10053-warning-alert-kubepodnotready --strict`

## Workflow follow-up

- The build pull request names the issue with `Plans #10053`, not `Closes #10053`. #10053 stays open until the agent comment below confirms the pods.
- Archive the change with `uv run devops openspec archive 10053-warning-alert-kubepodnotready` after every task is ticked and the checks pass.
- Pending an agent: after the release that carries this change is deployed to `homelab` and the tag bump of the devops-cli manifests is merged, at a time from the release time (earliest) to 7 days after it (latest), run `kubectl -n devops get pods -o wide`, read the pods of the roadmap jobs (label `app.kubernetes.io/name: devops-cli-job`; the step pods of implement Workflows also carry `app.kubernetes.io/component: roadmap-implement`), and post in one comment on #10053 that output and that no pod of them is in phase `Pending` or `Failed` with an `AGE` above 15 minutes. If a pod is, name it, its phase and its age, and add `kubectl -n devops get pod <name> -o jsonpath='{.metadata.creationTimestamp} {.status.startTime} {.status.containerStatuses[*].state.terminated.finishedAt}'`. State that the read is a snapshot and that the alert history in `homelab` is the record of the full window.
- Pending an agent: after the release, read the next comment of the Service on an implement item that ends Failed with no result. The command `uv run devops gh api repos/dan-petty/homelab/issues/<item number>/comments` prints the comments; the Service comment holds the log excerpt and the failure class. If the comment has no log excerpt (the text `implement_job_report_no_log`) and the class is `ci_infra` where the pod ended Failed, file a follow-up issue: the pod GC deleted the failed pod before the report, so the report must read `ClusterJob.exit_code` when the pod is gone. Post the result in one comment on #10053.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
