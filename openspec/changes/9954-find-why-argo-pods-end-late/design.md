# Design

## Context

The issue reports 10 of 112 trial shard pods ending 21 to 425 s after their result file, one shard (`branch-gate-trial-j6qf5`) reaching the 900 s deadline, and a reply that the `wait` container ended at most 16 s after `main` in all 208 trial pods, with the hung pod's log holding `1984 passed in 124.67s` and then no output until `DeadlineExceeded` (issue body; issue comment of 2026-12-14T15:50:58Z). This checkout holds none of the local trial evidence set, so this design uses the issue numbers for the observed delays and the checkout for the code and manifests.

The set of pods that one `branch-gate` run creates is 19. A Python probe of `k8s/devops/workflowtemplate-branch-gate.yaml` printed 4 pod templates (`gate` is the DAG entry, `prep`, `shard`, `lint`, `join` are the pod templates) and 19 pods: 1 `prep`, 14 `shard` (the `shard` sequence 1 to `shards`, default 14), 3 `lint` (`lint-types`, `lint-security`, `lint-rest`), and 1 `join`. `k8s/devops` holds 19 `workflowtemplate-*.yaml` files; this change adds the automatic join check to 1 of them (`branch-gate`), leaves the other 18 unchanged, and gives the command a `--workflow` query that can read any of them when the caller has access.

## Decisions

### D1: Detect a late pod from the last pytest summary and the main container finish time

The command `devops k8s argo-late-pod-check` compares two times for each pod:

- The summary time is the timestamp prefix of the last line of the timestamped `main` container log that matches the shard's pytest summary pattern `^=+ .*(passed|failed|error).* in [0-9.]+s` (`k8s/devops/workflowtemplate-branch-gate.yaml:374`). The timestamp prefix is the RFC3339 time that `kubectl logs --timestamps` and the Kubernetes log API add to each line; parse both times with `devops_cli.core.timestamps.parse_iso_utc`.
- The finish time is `finishedAt` of the `main` container in `status.containerStatuses`, where `name` is the constant main container name `CONST_ARGO_DEFAULT_LOG_CONTAINER` (`"main"`, `src/devops_cli/config/constants.py:3015`). `startedAt` is printed as the start time. A pod whose `main` container has no terminated status is skipped; a pod whose log holds no matching summary is skipped (so `prep`, a not-yet-terminated `join`, and any lint pod without a pytest summary are not findings).

A pod is late when `(finishedAt - summary_time).total_seconds()` is above `CONST_ARGO_LATE_POD_THRESHOLD_SECONDS`, set to 20 s. The threshold is above the coverage copy and result write that follow `make test` in the shard (`k8s/devops/workflowtemplate-branch-gate.yaml:371-374`; issue comment of 2026-12-15 `refine`), and the issue data has 10 late pods at 21 to 425 s, so 20 s leaves those findings above the threshold.

For each late pod the command prints the pod name, main container start and finish times, summary time, delay in seconds, and each event of the pod (event type, reason, message and time). Event text is masked with the repository's `mask_secrets` before printing. The command exits 1 when it reports a late pod or a failed cluster read (D2), 0 when it reports none, and lets Click exit 2 for a missing or conflicting option.

### D2: Read fixtures or the live cluster through the existing Kubernetes service

The pure logic lives in `src/devops_cli/k8s/argo_late_pod.py` and works on Kubernetes JSON mappings. Live API objects are converted with `kubernetes.client.ApiClient().sanitize_for_serialization`; fixture files are parsed with `json.loads`. The module holds the summary parser, the main container times, the pod event filter (events whose `involvedObject` is a Pod with the pod's name or UID), the late-pod finding, and the formatting inputs.

The command `src/devops_cli/commands/k8s/argo_late_pod_check.py` has two modes:

- Fixture mode when any of `--pod-json`, `--events-json` and `--log-file` is given. All three are then required; a missing one is a usage error. `--pod-json` holds one Pod object or a one-item PodList, `--events-json` holds an EventList or a list of Event objects, and `--log-file` holds that pod's timestamped main container log. More than one pod in `--pod-json` is a usage error because the one `--log-file` belongs to one pod. Fixture mode makes no external request.
- Live mode when no fixture option is given. `--workflow` is required; `--namespace` defaults to `DEFAULT_K8S_NAMESPACE`; `--context` is the optional Kubernetes context like the other `devops k8s` commands. The command calls `KubernetesService.get_instance()`:
  - `list_pods(namespace=..., label_selector=f"{WORKFLOW_POD_SELECTOR_LABEL}={workflow}", context=...)`, using `WORKFLOW_POD_SELECTOR_LABEL = "workflows.argoproj.io/workflow"` (`src/devops_cli/k8s/cluster_job.py:45`);
  - `list_events(namespace=..., context=...)` once and filters to the pods of the query;
  - `core_api(context)` once and `read_pod_log_text(core, pod_name, namespace, tail_lines=10000, container=CONST_ARGO_DEFAULT_LOG_CONTAINER, timestamps=True)` per pod whose main container has terminated (`src/devops_cli/k8s/service.py:108-129`; `src/devops_cli/k8s/service.py:336, 359`).

`--since` is a Go duration parsed by `durationpy.from_str`, default `DEFAULT_ARGO_LATE_POD_SINCE = "1h"`. Live mode keeps a pod only when its main container `finishedAt` is on or after `now - since`; the log is read with `timestamps=True` and bounded by 10000 lines, not by `since_seconds`, so the summary of a pod that finished inside the window is not cut off. `--since 1h` covers a gate run (900 s deadline, `k8s/devops/workflowtemplate-branch-gate.yaml:77`) and the 1 h pod lifetime after a failed run (`:79`).

A failed pod or event list read raises `KubernetesContextError` from the service (`src/devops_cli/k8s/service.py:336-373`); a failed log read raises the client error from `read_pod_log_text`. The command catches these, prints the masked error, prints no pass line and exits 1. A failed read is not a pass.

Dry run: the command uses `@dry_run_class("request-plan")` and `--dry-run`. A fixture run plans no request. A live run returns the plan of `plan_k8s_argo_late_pod_check` in `src/devops_cli/k8s/cluster_plans.py`: the labelled pod list, the event list, and a timestamped `main` log read for each workflow pod. It sends no request.

### D3: Run the check in the branch-gate join pod before the join result is reported

The join pod starts when every other pod has ended (`k8s/README.md:137`; `k8s/devops/workflowtemplate-branch-gate.yaml:234-241`). A successful Workflow then deletes its pods with `podGC: OnWorkflowSuccess` (`:83`), and a failed Workflow keeps them for `ttlStrategy.secondsAfterCompletion: 3600` (`:79`; `k8s/README.md:180-181`). The join pod is therefore the place where all shard and lint pod statuses still exist and their main container times are final.

In the join script (`k8s/devops/workflowtemplate-branch-gate.yaml:534-539`), after the coverage `if`/`else` block and before `report join`, add a `step` call:

```sh
step argo-late-pod-check devops k8s argo-late-pod-check \
  --namespace "{{workflow.namespace}}" --workflow "{{workflow.name}}" --since 1h
```

The template already substitutes `{{workflow.name}}` and `{{workflow.parameters.*}}` in its `args` (`k8s/devops/workflowtemplate-branch-gate.yaml:257, 269`), so the Workflow name and namespace need no new input or label read. Placing the call after the coverage block makes it run when a coverage step failed and when `REASON` is set from a failed prep, but a check failure does not skip the coverage steps. `step` records the return code in `/work/steps/index.tsv` (`k8s/devops/configmap-branch-gate.yaml:28-39`), and `report join` sets the join result to `rc: 1` when any step failed; `summary.py` then exits 1 (`k8s/devops/configmap-branch-gate.yaml:60-107, 218-255`). The failed step's own log holds the late pod lines, and `summary.py` prints the last 40 lines of each failed step (`k8s/README.md:180`).

The join runs `devops` from the runner image. The runner stage copies the `devops` console script and sets `PATH=/app/.venv/bin:$PATH` (`Dockerfile:132-150`), and the join command needs no mounted config file: `load_config` reads the active config layers and defaults when no file exists, and the client falls back to the in-cluster service account token and CA at `/var/run/secrets/kubernetes.io/serviceaccount/{token,ca.crt}` when kubeconfig has no matching context (`src/devops_cli/k8s/api.py:169-224`). `devops` stays on PATH after the join's `uv sync --locked --only-group coverage` because that sync creates a repository venv and does not remove `/app/.venv/bin`.

### D4: Give the join pod its own ServiceAccount with a namespaced read-only Role

Add `k8s/devops/rbac-branch-gate.yaml` and list it in `k8s/devops/kustomization.yaml`:

- ServiceAccount `branch-gate` in namespace `devops`, with `automountServiceAccountToken: false`.
- Role `branch-gate` in namespace `devops`: `apiGroups: [""]`, `resources: ["pods", "events"]`, `verbs: ["get", "list"]`; and `resources: ["pods/log"]`, `verbs: ["get"]`. No write verb, no Secret, no other group and no cluster scope.
- RoleBinding `branch-gate` binding ServiceAccount `branch-gate` to Role `branch-gate` in namespace `devops`.

The WorkflowTemplate keeps `automountServiceAccountToken: false` (`k8s/devops/workflowtemplate-branch-gate.yaml:73`), changes `serviceAccountName` from `devops-cli` to `branch-gate` (`:70`), and keeps `executor.serviceAccountName: argo-executor` (`:74-76`) unchanged. Only the `join` template gets a projected token volume named `kube-api-access` (serviceAccountToken with the default audience and expiration, plus the `ca.crt` and `namespace` configMap items, as in `k8s/devops/workflowtemplate-github-settings-drift.yaml:189-231`) and a `volumeMount` at `/var/run/secrets/kubernetes.io/serviceaccount` in its `container` (`k8s/devops/workflowtemplate-branch-gate.yaml:503-539`). The other 18 pods of a run run under `branch-gate` but mount no token.

The join template has its own `volumes` and `container.volumeMounts` lists while `templateDefaults` already holds the `work`, `home`, `tmp` and `lib` volumes and mounts (`k8s/devops/workflowtemplate-branch-gate.yaml:110-171`). Argo Workflows v4.1.7 merges template defaults by strategic merge patch (`workflow/controller/operator.go:4757` in v4.1.7), and `Template.Volumes` has `patchStrategy:"merge" patchMergeKey:"name"` (`pkg/apis/workflow/v1alpha1/workflow_types.go:769`), as does `Container.VolumeMounts` in the Kubernetes core API (`kubernetes/api` `core/v1/types.go`, `VolumeMounts` with `patchStrategy:"merge" patchMergeKey:"mountPath"`), so the join pod keeps the default volumes and mounts and adds the token volume and mount. Put a short comment next to the join volumes saying they merge with `templateDefaults`.

No NetworkPolicy change is needed: `argo-workflow-egress` already allows pods with the `workflows.argoproj.io/workflow` label (Argo adds it to Workflow pods) to reach the API server on TCP 6443 (`k8s/devops/networkpolicy.yaml:119-147`). The check reads only the API server; it uses no object store and no Gitea path.

### D5: Verify and leave the cause read to a post-release agent

- Unit and command tests (`tests/k8s/test_argo_late_pod.py`, `tests/commands/k8s/test_k8s_argo_late_pod_check.py`) prove the fixture findings, the 20 s boundary, pods without a summary, the live requests and output, the failed-read exit and the dry-run plan. Tests do not read the manifest files; the manifest hooks prove them.
- The manifest validators named in the spec scenario prove the manifests: `kubeconform`, `kube-linter` on the rendered `k8s/devops` base (with `k8s/devops/rbac-branch-gate.yaml`) and `argo-lint` on the WorkflowTemplate.
- The issue's acceptance asks to name the cause from one new late pod. This design makes that a post-release read: a branch-gate run that finds a late pod fails the Workflow, so `podGC` does not delete its pods, and the pods stay until the 1 h TTL. An agent runs `devops k8s argo-late-pod-check --namespace devops --workflow <workflow>` between 1 min and 45 min after the run ends, gets the pod events and main container start and finish times, and records the cause in the issue. The command output and this plan do not name the cause before that read.

## Rejected alternatives

- **Take the `wait` container end as the late end.** The issue reply reports that `wait` ended at most 16 s after `main` in all 208 trial pods, and the deadline pod's `main` log stops after the pytest summary. The check must compare the summary time with the `main` container finish time (`k8s/devops/workflowtemplate-branch-gate.yaml:371-374`).
- **Use Argo Workflows Prometheus metrics or kube-state-metrics.** The alternatives searches found no Kubernetes metric tool for this, and container duration metrics hold no pytest summary time, so they cannot separate script end from container end. The command reads pod status and timestamped logs from the Kubernetes API, which already holds both times.
- **Use `py-spy` alone as the check or metric.** It dumps a live process's stack and can name a blocking worker or child once a pod is hung, but it needs a live process, shows nothing for a pod that has ended, and is not a per-run check or metric (alternatives block of 2026-12-15). It remains a cause tool for a live hung pod.
- **A CronJob every 15 minutes.** A successful Workflow deletes its pods with `podGC: OnWorkflowSuccess` (`k8s/devops/workflowtemplate-branch-gate.yaml:83`), so a poll between runs can miss the pods entirely.
- **A manual command only.** The same GC removes the pods; an agent can miss the one run that was late or not be present before the TTL. The join pod runs the check on every run and fails the gate, so the late pod is seen and the failed Workflow keeps its pods for the post-release read.
- **Reuse ServiceAccount `devops-cli` with a Role.** `k8s/devops/serviceaccount.yaml:1` states that cluster Jobs have no Role and rely on it holding no API token; granting it pod and event read would widen every runner Job. The new ServiceAccount follows SC2 (`docs/SERVICE_PATTERNS.md:132`).
- **Reuse ServiceAccount `mcp-server`.** Its ClusterRole reads across the cluster and its pod-logs role is not scoped to namespace `devops` (`k8s/devops/mcp-server/clusterrole.yaml:1`), which is broader than the join pod needs.
- **Mount the token for every pod under `templateDefaults`.** `templateDefaults.volumes` applies to all 19 pods (`k8s/devops/workflowtemplate-branch-gate.yaml:169-170`); mounting it only in the join container and defining the volume on the join template keeps the token away from the other 18 pods, as SC2 requires.
- **Threshold 5 s or 60 s.** 5 s can flag a slow node doing the coverage copy and result write after `make test` (`k8s/devops/workflowtemplate-branch-gate.yaml:371-374`); 60 s misses the reported 21 to 59 s late pods (issue body).
- **Run `kubectl logs --timestamps` as a subprocess.** The repository's Kubernetes service already holds the client and caches the connection, and the command can run in-cluster with the pod service account (`src/devops_cli/k8s/service.py:108-129, 336-373`; `src/devops_cli/k8s/api.py:169-224`). A subprocess adds a binary and a context resolution path the runner image does not need for this read.

## Risks and Trade-offs

- The new command exists only in the runner image of a release that holds this change, while the WorkflowTemplate change syncs from the same merge. A gate run in the window before Image Updater moves the runner digest (`docs/CLUSTER.md:385-387`) would fail on an unknown command. This fails closed; wait for the runner image digest update before a gate run.
- A late pod now fails the gate, which can add a failing gate run when the defect occurs. That is the intended signal: the output names the late pod, and the failed Workflow keeps its pods for the cause read.
- The 20 s threshold can still report a genuinely slow-but-normal coverage copy on a busy node as late. The output names the pod and its times; a false finding is visible and can lower or raise the constant in a later change.
- The cause of the 10 trial late pods remains unknown until a new late pod occurs. There is no guarantee that a new late pod appears soon; the post-release step is pending until one does.
- The join pod's `--since 1h` covers the 900 s deadline and TTL; a future increase of the deadline above 1 h would need the option raised in the template.

## Open Questions

None. The threshold, join placement, ServiceAccount identity and post-release window are decided above from the issue evidence and the repository; the cause of the late pods is the unknown that the new check and post-release read answer, not a design question.
