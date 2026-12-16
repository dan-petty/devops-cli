# Design

## Context

The issue reports 10 of 112 trial shard pods that ended 21 to 425 s after their result file. One shard (`branch-gate-trial-j6qf5`) reached the 900 s deadline. A reply says that the `wait` container ended at most 16 s after `main` in all 208 trial pods. The log of the hung pod holds `1984 passed in 124.67s` and then no output until `DeadlineExceeded` (issue body; issue comment of 2026-12-14T15:50:58Z). This checkout holds none of the local trial evidence set. So this design uses the issue numbers for the observed delays and the checkout for the code and manifests.

One `branch-gate` run creates 19 pods. A Python probe of `k8s/devops/workflowtemplate-branch-gate.yaml` printed 4 pod templates and 19 pods. `gate` is the DAG entry. `prep`, `shard`, `lint` and `join` are the pod templates. The 19 pods are 1 `prep`, 14 `shard` (the `shard` sequence 1 to `shards`, default 14), 3 `lint` (`lint-types`, `lint-security`, `lint-rest`) and 1 `join`. This change adds a fifth pod template, the exit handler `late-pod-check`, and so a 20th pod.

`k8s/devops` holds 19 `workflowtemplate-*.yaml` files. This change adds the automatic check to 1 of them (`branch-gate`) and leaves the other 18 unchanged. The `--workflow` query of the command can read the pods of any of them when the caller has access.

## Decisions

### D1: Detect a late pod from the last pytest summary and the main container finish time

The command `devops k8s argo-late-pod-check` compares two times for each pod.

- The summary time is the timestamp prefix of the last line of the timestamped `main` container log that matches the shard's pytest summary pattern `^=+ .*(passed|failed|error).* in [0-9.]+s` (`k8s/devops/workflowtemplate-branch-gate.yaml:374`). The prefix is the RFC3339 time that `kubectl logs --timestamps` and the Kubernetes log API add to each line. Parse both times with `devops_cli.core.timestamps.parse_iso_utc`.
- The finish time is `finishedAt` of the `main` container in `status.containerStatuses`. The `name` is the constant main container name `CONST_ARGO_DEFAULT_LOG_CONTAINER` (`"main"`, `src/devops_cli/config/constants.py:3015`). `startedAt` is the start time that the command prints.
- The command skips a pod whose `main` container has no terminated status. It skips a pod whose log holds no matching summary. So `prep`, a pod that still runs, and a lint pod without a pytest summary are not findings.

A pod is late when `(finishedAt - summary_time).total_seconds()` is above `CONST_ARGO_LATE_POD_THRESHOLD_SECONDS`, set to 20 s. The threshold is above the coverage copy and result write that follow `make test` in the shard (`k8s/devops/workflowtemplate-branch-gate.yaml:371-374`; issue comment of 2026-12-15 `refine`). The issue data has 10 late pods at 21 to 425 s, so 20 s leaves those findings above the threshold.

For each late pod the command prints the pod name, the main container start and finish times, the summary time and the delay in seconds. It also prints each event of the pod (event type, reason, message and time). The command masks event text with the repository's `mask_secrets` before it prints. The command exits 1 when it reports a late pod or a failed cluster read (D2). It exits 0 when it reports none. Click exits 2 for a missing or conflicting option.

### D2: Read fixtures or the live cluster through the existing Kubernetes service

The pure logic lives in `src/devops_cli/k8s/argo_late_pod.py` and works on Kubernetes JSON mappings. Live API objects are converted with `kubernetes.client.ApiClient().sanitize_for_serialization`. Fixture files are parsed with `json.loads`. The module holds the summary parser, the main container times, the pod event filter, the late-pod finding and the formatting inputs. The event filter keeps events whose `involvedObject` is a Pod with the pod's name or UID.

The command `src/devops_cli/commands/k8s/argo_late_pod_check.py` has two modes.

- Fixture mode starts when any of `--pod-json`, `--events-json` and `--log-file` is given. All three are then required, and a missing one is a usage error. `--pod-json` holds one Pod object or a one-item PodList. `--events-json` holds an EventList or a list of Event objects. `--log-file` holds the timestamped main container log of that pod. More than one pod in `--pod-json` is a usage error, because the one `--log-file` belongs to one pod. Fixture mode makes no external request.
- Live mode starts when no fixture option is given. `--workflow` is required. `--namespace` defaults to `DEFAULT_K8S_NAMESPACE`. `--context` is the optional Kubernetes context, as in the other `devops k8s` commands. The command calls `KubernetesService.get_instance()` and then makes these calls:
  - `list_pods(namespace=..., label_selector=f"{WORKFLOW_POD_SELECTOR_LABEL}={workflow}", context=...)`, with `WORKFLOW_POD_SELECTOR_LABEL = "workflows.argoproj.io/workflow"` (`src/devops_cli/k8s/cluster_job.py:45`).
  - `list_events(namespace=..., context=...)` once. The command filters the result to the pods of the query.
  - `core_api(context)` once, and then `read_pod_log_text(core, pod_name, namespace, tail_lines=10000, container=CONST_ARGO_DEFAULT_LOG_CONTAINER, timestamps=True)` for each pod whose main container has terminated (`src/devops_cli/k8s/service.py:108-129`; `src/devops_cli/k8s/service.py:336, 359`).

`--since` is a Go duration that `durationpy.from_str` parses. The default is `DEFAULT_ARGO_LATE_POD_SINCE = "1h"`. Live mode keeps a pod only when its main container `finishedAt` is on or after `now - since`. The command reads the log with `timestamps=True`. A bound of 10000 lines limits the log, not `since_seconds`. So the summary of a pod that finished inside the window is not cut off. `--since 1h` covers a gate run (900 s deadline, `k8s/devops/workflowtemplate-branch-gate.yaml:77`) and the 1 h pod lifetime after a failed run (`:79`).

A failed pod list or event list read raises `KubernetesContextError` from the service (`src/devops_cli/k8s/service.py:336-373`). A failed log read raises the client error from `read_pod_log_text`. The command catches each of these errors, prints the masked error, prints no pass line and exits 1. A failed read is not a pass.

Dry run: the command uses `@dry_run_class("request-plan")` and `--dry-run`. A fixture run plans no request. A live run returns the plan of `plan_k8s_argo_late_pod_check` in `src/devops_cli/k8s/cluster_plans.py`. The plan holds the labelled pod list, the event list and a timestamped `main` log read for each workflow pod. It sends no request.

### D3: Run the check in an exit handler pod, not in the join pod

Decision (owner rule: decide an open design question and report): the check runs in the exit handler `late-pod-check` of WorkflowTemplate `branch-gate`. It does not run in the `join` pod.

The first plan put the check in the `join` pod. A review proved that this check cannot see the one proven case. The `join` depends on every shard (`k8s/devops/workflowtemplate-branch-gate.yaml:234-241`). When a shard hangs until the 900 s Workflow deadline, no `join` pod is created. Argo Workflows v4.1.7 returns no pod for a template when the remaining Workflow deadline is 0 or less (`workflow/controller/workflowpod.go:458-459`). That rule skips an exit handler pod (`workflow/controller/workflowpod.go:453`, comment: "ignore the workflow deadline for exit handler so they still run if the deadline has passed").

The v4.1.7 source gives these facts for an exit handler:

- The exit handler starts when the entry node of the Workflow has ended (`workflow/controller/operator.go:503-510`).
- The code that fails pending nodes after the deadline skips nodes of the exit handler (`workflow/controller/operator.go:1467`).
- A failed exit handler marks a Workflow that succeeded as failed (`workflow/controller/operator.go:554-562`).
- The Workflow completes after the exit handler. So `podGC: OnWorkflowSuccess` (`k8s/devops/workflowtemplate-branch-gate.yaml:83`) cannot delete the pods before the check reads them. A failed Workflow keeps its pods for `ttlStrategy.secondsAfterCompletion: 3600` (`:79`; `k8s/README.md:180-181`).
- Live proof on the cluster (`trial-exit-handler-9954-p52nh`, `activeDeadlineSeconds: 60`, 300 s sleep step, deleted after the run): `status.phase` ended `Failed` (`DeadlineExceeded` on the step pod at `2026-12-16T00:08:00Z`), its `main` container reported `state.terminated` (`exitCode: 143`, `reason: Error`, `startedAt: 2026-12-16T00:07:03Z`, `finishedAt: 2026-12-16T00:08:00Z`), and node `trial-exit-handler-9954-p52nh.onExit` ran afterward (`00:08:09Z` to `00:08:13Z`) and ended `Succeeded`.

The change in `k8s/devops/workflowtemplate-branch-gate.yaml`:

- Set `spec.onExit: late-pod-check`.
- Add the template `late-pod-check`. It is a `container` template with the runner image and `activeDeadlineSeconds: 120`. Its argument is:

```sh
devops k8s argo-late-pod-check --namespace "{{workflow.namespace}}" --workflow "{{workflow.name}}" --since 1h
```

The Workflow name and namespace come from the global variables `{{workflow.name}}` and `{{workflow.namespace}}`. The template needs no new input and no label read. The `join` script and the ConfigMap `branch-gate-lib` stay unchanged. So the comment in `k8s/devops/configmap-branch-gate.yaml:45-46` (a skipped group holds no step) stays true.

The exit handler pod uses the command exit code as its result. A late pod, or a failed cluster read, fails the pod and so the Workflow. The exit handler runs after a green `join`, so a late pod fails an otherwise green gate. Its own log holds the late pod lines. The exit handler lists its own pod too. That pod has no terminated `main` container, so the command skips it.

The exit handler pod runs `devops` from the runner image. The runner stage copies the `devops` console script and sets `PATH=/app/.venv/bin:$PATH` (`Dockerfile:132-150`). The command needs no mounted config file. `load_config` reads the active config layers and defaults when no file exists. The client falls back to the in-cluster service account token and CA at `/var/run/secrets/kubernetes.io/serviceaccount/{token,ca.crt}` when kubeconfig has no matching context (`src/devops_cli/k8s/api.py:169-224`).

### D4: Give the exit handler its own ServiceAccount with a namespaced read-only Role

Add `k8s/devops/rbac-branch-gate.yaml` and list it in `k8s/devops/kustomization.yaml`.

- ServiceAccount `branch-gate` in namespace `devops`, with `automountServiceAccountToken: false`.
- Role `branch-gate` in namespace `devops`. One rule has `apiGroups: [""]`, `resources: ["pods", "events"]`, `verbs: ["get", "list"]`. A second rule has `resources: ["pods/log"]`, `verbs: ["get"]`. The Role has no write verb, no Secret, no other group and no cluster scope.
- RoleBinding `branch-gate` that binds ServiceAccount `branch-gate` to Role `branch-gate` in namespace `devops`.

The WorkflowTemplate keeps `automountServiceAccountToken: false` (`k8s/devops/workflowtemplate-branch-gate.yaml:73`). It changes `serviceAccountName` from `devops-cli` to `branch-gate` (`:70`). It keeps `executor.serviceAccountName: argo-executor` (`:74-76`).

Only the `late-pod-check` template gets a projected token volume named `kube-api-access`. The volume holds the `serviceAccountToken` source with the default audience and expiration, and the `ca.crt` and `namespace` configMap items, as in `k8s/devops/workflowtemplate-github-settings-drift.yaml:189-229`. The container mounts it at `/var/run/secrets/kubernetes.io/serviceaccount`. The other 19 pods of a run run under `branch-gate` but mount no token.

The template has its own `volumes` and `container.volumeMounts` lists. `templateDefaults` already holds the `work`, `home`, `tmp` and `lib` volumes and mounts (`k8s/devops/workflowtemplate-branch-gate.yaml:110-179`). Argo Workflows v4.1.7 merges template defaults by strategic merge patch (`workflow/controller/operator.go:4757`). `Template.Volumes` has `patchStrategy:"merge" patchMergeKey:"name"` (`pkg/apis/workflow/v1alpha1/workflow_types.go:769`). `Container.VolumeMounts` in the Kubernetes core API has `patchStrategy:"merge" patchMergeKey:"mountPath"` (`kubernetes/api` `core/v1/types.go`). So the exit handler pod keeps the default volumes and mounts and adds the token volume and mount. Put a short comment next to the volumes that says they merge with `templateDefaults`.

No NetworkPolicy change is needed. `argo-workflow-egress` already lets pods with the `workflows.argoproj.io/workflow` label reach the API server on TCP 6443. Argo adds that label to Workflow pods (`k8s/devops/networkpolicy.yaml:119-147`). The check reads only the API server. It uses no object store and no Gitea path.

### D5: Verify, and leave the cause read to a post-release agent

- Unit and command tests prove the command. They are `tests/k8s/test_argo_late_pod.py` and `tests/commands/k8s/test_k8s_argo_late_pod_check.py`. They cover the fixture findings, the 20 s boundary and pods without a summary. They also cover the live requests and output, the failed-read exits (pod list, event list and log read) and the dry-run plan. The tests do not read the manifest files.
- The manifest validators `kubeconform`, `kube-linter` and `argo-lint` prove only that the manifests are valid. They do not prove the read-only sentence. A review showed that `devops k8s lint k8s/devops` still passed when the Role rules held `secrets`, `pods/exec`, `delete` and `create`.
- Decision on the read-only sentence: keep it, and verify it after release with commands that fail when the Role widens. The owner rule is that tests cover source code, not manifest values. So no repository test reads the Role. An agent runs `kubectl auth can-i` as the ServiceAccount and a `jq` query on the live WorkflowTemplate (`## Workflow follow-up` in `tasks.md`). The agent runs both read-only commands once the manifests sync. A custom `kube-linter` check was rejected: the `access-to-resources` template applies to every RoleBinding of the base, not to one Role.
- A temporary WorkflowTemplate trial (`trial-exit-handler-9954-p52nh`, deleted after the run) already proved the premise of D3 on the live cluster: the `.onExit` pod ran and succeeded after the 60 s Workflow deadline passed.
- The issue acceptance asks to name the cause from one new late pod. This design makes that a post-release read. A gate run that finds a late pod fails the Workflow, so `podGC` does not delete its pods. The pods stay until the 1 h TTL. An agent reads the log of the exit handler pod. The agent runs `devops k8s argo-late-pod-check --namespace devops --workflow <workflow>` between 1 min and 45 min after the run ends. The agent gets the pod events and the main container start and finish times, and records the cause in the issue. Neither the command output nor this plan names the cause before that read.
- The build pull request uses `Closes #9954`, because pull request grounding blocks an implement pull request that closes no issue. The agent that reads the first new late pod records the cause in one comment on #9954 with the marker `<!-- devops-roadmap-agent-result -->`.

## Rejected alternatives

- **Run the check in the `join` pod.** The `join` never runs when a shard hangs until the Workflow deadline, and that is the one proven case (D3). The check there covers only late pods that end inside the deadline.
- **Keep the check in the `join` pod and read a deadline pod by hand.** This covers the proven case only by a manual step. The exit handler is one template and needs no new code, so it is the smaller honest option.
- **Take the `wait` container end as the late end.** The issue reply reports that `wait` ended at most 16 s after `main` in all 208 trial pods. The `main` log of the deadline pod stops after the pytest summary. The check must compare the summary time with the `main` container finish time (`k8s/devops/workflowtemplate-branch-gate.yaml:371-374`).
- **Use Argo Workflows Prometheus metrics or kube-state-metrics.** The alternatives searches found no Kubernetes metric tool for this. Container duration metrics hold no pytest summary time, so they cannot separate script end from container end. The command reads pod status and timestamped logs from the Kubernetes API, which holds both times.
- **Use `py-spy` alone as the check or metric.** It dumps the stack of a live process and can name a blocking worker or child once a pod is hung. It needs a live process and shows nothing for a pod that has ended. It is not a per-run check or metric (alternatives block of 2026-12-15). It remains a cause tool for a live hung pod.
- **A CronJob every 15 minutes.** A successful Workflow deletes its pods with `podGC: OnWorkflowSuccess` (`k8s/devops/workflowtemplate-branch-gate.yaml:83`). A poll between runs can miss the pods entirely.
- **A manual command only.** The same GC removes the pods. An agent can miss the one run that was late, or not be present before the TTL. The exit handler runs the check on every run and fails the gate. So the late pod is seen, and the failed Workflow keeps its pods for the cause read.
- **Reuse ServiceAccount `devops-cli` with a Role.** `k8s/devops/serviceaccount.yaml:1` states that cluster Jobs have no Role and hold no API token. A pod and event read would widen every runner Job. The new ServiceAccount follows SC2 (`docs/SERVICE_PATTERNS.md:132`).
- **Reuse ServiceAccount `mcp-server`.** Its ClusterRole reads across the cluster, and its pod-logs role is not scoped to namespace `devops` (`k8s/devops/mcp-server/clusterrole.yaml:1`). That is broader than the exit handler needs.
- **Mount the token for every pod under `templateDefaults`.** `templateDefaults.volumes` applies to all pods (`k8s/devops/workflowtemplate-branch-gate.yaml:169-179`). Define the volume only on the exit handler template and mount it only in its container. This keeps the token away from the other 19 pods, as SC2 requires.
- **Threshold 5 s or 60 s.** 5 s can flag a slow node that does the coverage copy and result write after `make test` (`k8s/devops/workflowtemplate-branch-gate.yaml:371-374`).
  60 s misses the reported 21 to 59 s late pods (issue body).
- **Run `kubectl logs --timestamps` as a subprocess.** The repository's Kubernetes service already holds the client and caches the connection. The command can run in-cluster with the pod service account (`src/devops_cli/k8s/service.py:108-129, 336-373`; `src/devops_cli/k8s/api.py:169-224`). A subprocess adds a binary and a context path that the runner image does not need for this read.

## Risks and Trade-offs

- The new command exists only in the runner image of a release that holds this change. The WorkflowTemplate change syncs from the same merge. A gate run before Image Updater moves the runner digest (`docs/CLUSTER.md:385-387`) fails on an unknown command. This fails closed. Wait for the runner image digest update before a gate run.
- The exit handler adds one pod start after the `join`. This time counts toward the gate mean of 300 s (#9756). The other pods use the same runner image with `imagePullPolicy: IfNotPresent`, so the start is short. The agent reads the added time from `finishedAt` minus `startedAt` of the `.onExit` node in the first gate runs after release. If the added time is more than 10 s, file a follow-up issue.
- A late pod now fails the gate. This can add a failing gate run when the defect occurs. That is the intended signal. The output names the late pod, and the failed Workflow keeps its pods for the cause read.
- The 20 s threshold can still report a genuinely slow but normal coverage copy on a busy node as late. The output names the pod and its times. A false finding is visible, and a later change can lower or raise the constant.
- The command skips a pod whose `main` container has no terminated status. The live deadline trial (`trial-exit-handler-9954-p52nh`) showed that a pod stopped at the deadline does report a terminated `main` container (`exitCode: 143`, `reason: Error`, `finishedAt` set). If an eviction or other stop ever leaves a failed pod with no terminated `main` status, file a follow-up issue to inspect `status.phase == "Failed"` pods too.
- The cause of the 10 trial late pods stays unknown until a new late pod occurs. A new late pod may not appear soon. The post-release step is pending until one does.
- The `--since 1h` window covers the 900 s deadline and the pod TTL. A deadline above 1 h would need a higher `--since` in the template.

## Open Questions

None. The threshold, the exit handler placement, the ServiceAccount identity and the post-release window are decided above from the issue evidence and the repository. The cause of the late pods is the unknown that the new check and the post-release read answer. It is not a design question.
