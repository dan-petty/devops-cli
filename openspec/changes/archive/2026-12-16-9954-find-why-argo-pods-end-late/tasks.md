# Tasks

## 1. Add the late-pod check command

Kind: behavior. Reads: `src/devops_cli/k8s/service.py`, `src/devops_cli/k8s/api.py`, `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/k8s/cluster_plans.py`, `src/devops_cli/commands/k8s/__init__.py`, `src/devops_cli/commands/k8s/diagnostics.py`, `src/devops_cli/commands/k8s/searxng_check.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/core/timestamps.py`, `k8s/devops/workflowtemplate-branch-gate.yaml:369-380`, `tests/commands/k8s/test_k8s_volume_reclaim.py`, `tests/support/fakes/kubernetes.py`. Changes: `tests/k8s/test_argo_late_pod.py`, `tests/commands/k8s/test_k8s_argo_late_pod_check.py`, `src/devops_cli/k8s/argo_late_pod.py`, `src/devops_cli/commands/k8s/argo_late_pod_check.py`, `src/devops_cli/commands/k8s/__init__.py`, `src/devops_cli/k8s/cluster_plans.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`.

- [x] 1.1 Write failing tests first. On the base, the new tests fail to import the module or the command.
  - In `tests/k8s/test_argo_late_pod.py`, test these cases. The last pytest summary line gives its time after its timestamp prefix, also for nanosecond timestamps. A pod with a 20 s delay is not late, and one above 20 s is late. A pod without a summary, or without a terminated `main` container, is ignored. The times come from the `main` entry of `status.containerStatuses` (`startedAt` and `finishedAt`). Events are filtered to the pod's `involvedObject` name or UID.
  - In `tests/commands/k8s/test_k8s_argo_late_pod_check.py`, use the `cli` and `cluster` fixtures of `tests/commands/k8s/test_k8s_volume_reclaim.py` and `tests/support/fakes/kubernetes.py`. A fixture pod whose last summary is 21 s before `finishedAt` exits 1. It prints the pod name, both times, the 21 s delay, the event reason and the event message. A 5 s fixture and an exactly 20 s fixture exit 0 with no late pod. A fixture with no summary exits 0.
  - A live query `--namespace devops --workflow branch-gate-abc --since 1h` against `FakeCluster` records `list_namespaced_pod` with `label_selector` `workflows.argoproj.io/workflow=branch-gate-abc`. It records `list_namespaced_event` for `devops`. It records `read_namespaced_pod_log` with `timestamps=True` and `container="main"`. It prints the late pod. A pod whose `main` container still runs is ignored.
  - Failed reads: make `cluster.fail("list_namespaced_pod", ...)`, `cluster.fail("list_namespaced_event", ...)` and `cluster.fail("read_namespaced_pod_log", ...)` raise `api_exception(403, "Forbidden", message="token=" + "a" * 40)`, one case for each. Each case exits nonzero, prints the masked error without the token and prints no pass line.
  - `--dry-run` exits 0 with no cluster call and prints the labelled pod list, the event list and the timestamped `main` log request. `--pod-json` without `--events-json` or `--log-file` exits 2. A two-pod `PodList` in fixture mode exits 2.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_argo_late_pod.py tests/commands/k8s/test_k8s_argo_late_pod_check.py` (fails before 1.2 and 1.3, passes after)
- [x] 1.2 Add `CONST_ARGO_LATE_POD_THRESHOLD_SECONDS: Final[int] = 20` to `src/devops_cli/config/constants.py` and `DEFAULT_ARGO_LATE_POD_SINCE: str = "1h"` to `src/devops_cli/config/defaults.py`. Add `src/devops_cli/k8s/argo_late_pod.py` with the pure mapping-based functions:
  - `pytest_summary_time(log: str) -> datetime | None`. Strip the leading RFC3339 timestamp, match `^=+ .*(passed|failed|error).* in [0-9.]+s`, parse with `parse_iso_utc`, and take the last match.
  - `main_container_times(pod) -> tuple[datetime | None, datetime | None]`. It reads the terminated `main` entry, else `None`.
  - `pod_events(pod, events)`. It filters `involvedObject.kind == "Pod"` and name or UID, and orders by event time when present.
  - `LatePod` and `late_pod(pod, events, log)`. The function returns `None` when there is no summary, no terminated status or a delay at or below the threshold.
  - Convert live API objects with `ApiClient().sanitize_for_serialization`. Parse fixture files with `json.loads`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_argo_late_pod.py tests/commands/k8s/test_k8s_argo_late_pod_check.py`
- [x] 1.3 Add `src/devops_cli/commands/k8s/argo_late_pod_check.py` and register `argo-late-pod-check` in `src/devops_cli/commands/k8s/__init__.py`.
  - Options: `--pod-json`, `--events-json`, `--log-file` (all or none; one pod only), `--namespace` (default `DEFAULT_K8S_NAMESPACE`), `--workflow`, `--since`, `--context` and `--dry-run`. `--since` has the default `DEFAULT_ARGO_LATE_POD_SINCE`. Parse it with `durationpy.from_str`, and reject a non-positive or unreadable duration.
  - In live mode, require `--workflow`. Call `list_pods(namespace=..., label_selector=f"{WORKFLOW_POD_SELECTOR_LABEL}={workflow}", context=...)` and `list_events(namespace=..., context=...)`. Call `core_api(context)` once, and `read_pod_log_text(core, name, namespace, tail_lines=10000, container=CONST_ARGO_DEFAULT_LOG_CONTAINER, timestamps=True)` for each pod whose `main` container has terminated. Keep pods whose `finishedAt` is on or after `now - since`.
  - Print each late pod and its events through new `K8sCommandHelp` fields in `src/devops_cli/lang/en/help.py` and new `K8sMessages` fields in `src/devops_cli/lang/en/messages.py`. Mask event text with `mask_secrets`.
  - Exit 1 on a late pod or on a failed pod list, event list or log read. For a failed read, print the masked error and no pass line. Exit 0 when there is no late pod.
  - Decorate with `@dry_run_class("request-plan")`. Add `plan_k8s_argo_late_pod_check(namespace, workflow)` to `src/devops_cli/k8s/cluster_plans.py` with the labelled pod list, event list and timestamped `main` log requests. The plan is empty for fixtures.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_argo_late_pod.py tests/commands/k8s/test_k8s_argo_late_pod_check.py tests/invariants/test_dry_run_class_ratchet.py`
- [x] 1.4 Regenerate the command documents. After 1.3 and before this task, `uv run devops docs check` fails with a stale command document.
  - Verification: `$ uv run devops docs generate && grep -q argo-late-pod-check docs/CLI_REFERENCE.md && grep -q argo-late-pod-check docs/commands/k8s.md` (fails on the base: the command does not exist)
  - Verification (regression guard, passes on the base): `$ uv run devops docs check`
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_argo_late_pod.py tests/commands/k8s/test_k8s_argo_late_pod_check.py tests/invariants/test_dry_run_class_ratchet.py`

## 2. Add the RBAC and the exit handler to the branch gate

Kind: manifests. Reads: `k8s/devops/workflowtemplate-branch-gate.yaml`, `k8s/devops/kustomization.yaml`, `k8s/devops/workflowtemplate-github-settings-drift.yaml`, `k8s/devops/mcp-server/clusterrole.yaml`, `k8s/devops/serviceaccount.yaml`, `k8s/devops/networkpolicy.yaml`, `docs/SERVICE_PATTERNS.md`. Changes: `k8s/devops/rbac-branch-gate.yaml`, `k8s/devops/kustomization.yaml`, `k8s/devops/workflowtemplate-branch-gate.yaml`.

- [x] 2.1 Create `k8s/devops/rbac-branch-gate.yaml` with ServiceAccount `branch-gate` (`automountServiceAccountToken: false`), Role `branch-gate` in namespace `devops` and RoleBinding `branch-gate`. The Role allows `pods` and `events` with `get` and `list`, and `pods/log` with `get`. It has no other resource or verb. Add the file to the resources of `k8s/devops/kustomization.yaml`.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` (a validity check; the read-only sentence check is under `## Workflow follow-up`)
- [x] 2.2 In `k8s/devops/workflowtemplate-branch-gate.yaml`, make these changes.
  - Set `spec.serviceAccountName: branch-gate`. Update the comment beside `automountServiceAccountToken: false` to say that only the exit handler pod mounts its token. Keep `executor.serviceAccountName: argo-executor`.
  - Set `spec.onExit: late-pod-check`. Add the container template `late-pod-check` with the runner image, `activeDeadlineSeconds: 120` and the argument `devops k8s argo-late-pod-check --namespace "{{workflow.namespace}}" --workflow "{{workflow.name}}" --since 1h`.
  - In that template add a template-level `volumes` entry `kube-api-access`. It holds the projected `serviceAccountToken`, `kube-root-ca.crt` `ca.crt` and `metadata.namespace` sources (as in `workflowtemplate-github-settings-drift.yaml:213-229`). Add a container `volumeMounts` entry at `/var/run/secrets/kubernetes.io/serviceaccount`. Add the comment that these volumes merge with `templateDefaults`.
  - Leave the `join` template and `k8s/devops/configmap-branch-gate.yaml` unchanged.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
- [x] 2.3 Run the three manifest validators together, with the rendered `k8s/devops` base and the new RBAC file.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files`

## 3. Document the exit handler check and its read path

Kind: documents. Reads: `k8s/README.md`, `docs/SDLC.md`, `CONTRIBUTING.md`, `k8s/devops/workflowtemplate-branch-gate.yaml`, `k8s/devops/networkpolicy.yaml`, `docs/SERVICE_PATTERNS.md`. Changes: `k8s/README.md`, `docs/SDLC.md`, `CONTRIBUTING.md`.

- [x] 3.1 Update the Branch Gate section of `k8s/README.md`. Add a row for the exit handler `late-pod-check` to the pod table. It runs `devops k8s argo-late-pod-check` after the DAG, also after the Workflow deadline. It fails the Workflow on a late pod. Add the ServiceAccount `branch-gate` with its namespaced read-only Role for pods, pod logs and events, and the projected token only in the exit handler pod. Name the 20 s threshold and the `--since 1h` window. Say that a failed Workflow keeps its pods for the post-release read, with the command. Add the API server path of `argo-workflow-egress` (TCP 6443) to the network path. Add `rbac-branch-gate.yaml` beside `serviceaccount.yaml` in the `k8s/devops` file tree. Name the new check in the Read a failure steps. Update the sentence that gives the exit status of the gate, so that it names the exit handler.
  - Verification: `$ grep -q argo-late-pod-check k8s/README.md && grep -q rbac-branch-gate.yaml k8s/README.md` (fails on the base)
  - Verification (regression guard, passes on the base): `$ uv run devops docs check`
- [x] 3.2 Update the Branch Gate paragraph of `docs/SDLC.md`. Say that the exit handler of the gate runs `devops k8s argo-late-pod-check` and fails the Workflow when a pod ended more than 20 s after its last pytest summary. Update step 2 of the Branch Gate in `CONTRIBUTING.md`. Say that the Workflow fails on such a late pod and that the log of the exit handler pod names the pod and its events.
  - Verification: `$ grep -q argo-late-pod-check docs/SDLC.md && grep -q argo-late-pod-check CONTRIBUTING.md` (fails on the base)
  - Verification (regression guard, passes on the base): `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: `Makefile`, `openspec/changes/archive/2026-12-16-9954-find-why-argo-pods-end-late/.openspec.yaml`. Changes: none.

- [x] 4.1 Run the targeted tests and the manifest validators.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_argo_late_pod.py tests/commands/k8s/test_k8s_argo_late_pod_check.py tests/invariants/test_dry_run_class_ratchet.py`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files`
- [x] 4.2 Run the lint target of the repository.
  - Verification: `$ make lint`
- [x] 4.3 Run the test suite with the coverage floor.
  - Verification: `$ make test`
- [x] 4.4 Prove that the change folder is valid. Both commands are regression guards: they pass on the base too.
  - Verification (regression guard): `$ uv run devops docs check && openspec validate 9954-find-why-argo-pods-end-late --strict`

## Workflow follow-up

- The build pull request names the issue with `Closes #9954`, because pull request grounding blocks an implement pull request that closes no issue. The agent step of the post-release read records the cause in one comment on #9954 with the marker `<!-- devops-roadmap-agent-result -->`.
- Archive the change with `uv run devops openspec archive 9954-find-why-argo-pods-end-late` after every task is ticked and the checks pass.
- Pending an agent: after the manifests sync, verify the read-only Role and token mount on the live cluster by running `for c in "get secrets" "create pods/exec" "delete pods" "create pods"; do kubectl auth can-i $c --as=system:serviceaccount:devops:branch-gate -n devops; done` (prints `no` four times), `for c in "get pods" "list events" "get pods/log"; do kubectl auth can-i $c --as=system:serviceaccount:devops:branch-gate -n devops; done` (prints `yes` three times), and `kubectl get workflowtemplate branch-gate -n devops -o json | jq -e '[.spec.templates[] | select(any(.volumes[]?; .name | startswith("kube-api-access"))) | .name] == ["late-pod-check"]'`, and post the results in one comment on #9954.
- Pending an agent: after the first `branch-gate` runs on the new release, read the added time of the `.onExit` node (`finishedAt` minus `startedAt` from `kubectl -n devops get workflow <workflow> -o json`; if above 10 s, file a follow-up issue) and post the result in one comment on #9954.
- Pending an agent: wait for a `branch-gate` run on a release that holds this change to report a late pod. Read the log of the exit handler pod. Then run `uv run devops k8s argo-late-pod-check --namespace devops --workflow <workflow>` earliest 1 min and latest 45 min after the run ends (within the 1 h Workflow TTL). Post one comment on #9954. It holds the pod name, the pod events, the main container start and finish times, the pytest summary time and delay, and the named cause. Then close #9954.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
