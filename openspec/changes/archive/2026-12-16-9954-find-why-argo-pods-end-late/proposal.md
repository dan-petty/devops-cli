# Proposal: #9954

## Why

Trial runs of the `branch-gate` Workflow show shard pods that end long after their script wrote its result. In the trial, 10 of 112 shard pods ended 21 to 425 s after the script wrote the result file. One shard (`branch-gate-trial-j6qf5`) ran until the 900 s deadline (`k8s/devops/workflowtemplate-branch-gate.yaml:77`; issue body). Each late pod adds its delay to the gate run time. The gate goal is a mean of 300 s or less (#9756).

The delay is in the end of the `main` container, not in the Argo `wait` container. The issue reply of 2026-12-14 reports that the `wait` container ended at most 16 s after the `main` container in all 208 trial pods. The pod that reached the deadline hung in `main`. Its log holds `1984 passed in 124.67s` and then no output until the kubelet event `DeadlineExceeded`. The cause of the other 9 late pods is unknown until one new late pod is read with its pod events and container times.

No check or metric shows a late pod today. A successful Workflow deletes its pods with `podGC: OnWorkflowSuccess` (`k8s/devops/workflowtemplate-branch-gate.yaml:83`). The issue notes that other Argo Workflows of the cluster may have the same delay.

A check in the `join` pod cannot see the one proven case. The `join` pod waits for every shard (`k8s/devops/workflowtemplate-branch-gate.yaml:234-241`). When a shard hangs until the 900 s Workflow deadline, Argo creates no new pod for a template that is not an exit handler (`workflow/controller/workflowpod.go:453-459` in Argo Workflows v4.1.7). So no `join` pod runs. An exit handler pod does run after the deadline, so the check runs there.

## What Changes

- Add the read-only command `devops k8s argo-late-pod-check`. It finds the last pytest summary in a timestamped `main` container log. It compares that time with the main container `terminated.finishedAt` time from the pod status. It reports each delay above 20 s with the pod name, the main container start and finish times, the timing and the pod events.
- The command accepts offline fixtures (`--pod-json`, `--events-json`, `--log-file`) and a live query (`--namespace`, `--workflow`, `--since`). The live query reads pods with the label selector `workflows.argoproj.io/workflow=<workflow>`, their events and their timestamped `main` container logs through the existing Kubernetes service.
- In WorkflowTemplate `branch-gate`, add the exit handler `late-pod-check` (`spec.onExit`). It runs the command for its own Workflow after the DAG ends, also when the Workflow deadline has passed. The Workflow fails when the command finds a late pod, or when a cluster read fails. The pods of a failed Workflow stay for the `ttlStrategy` time. A successful Workflow deletes its pods only after the exit handler ends.
- Add `k8s/devops/rbac-branch-gate.yaml` with ServiceAccount `branch-gate`, a namespaced read-only Role for `pods`, `pods/log` and `events`, and its RoleBinding. WorkflowTemplate `branch-gate` uses ServiceAccount `branch-gate`. Only the `late-pod-check` template mounts a projected token, at `/var/run/secrets/kubernetes.io/serviceaccount`. Other pods mount no token.
- Add a post-release read for an agent. After the next run that reports a late pod, the agent reads the exit handler log. The agent also runs the command while the failed Workflow keeps its pods (1 h `ttlStrategy`, `k8s/devops/workflowtemplate-branch-gate.yaml:79`). The agent names the cause in the issue.
- Add a post-release check for the read-only sentence. The agent runs `kubectl auth can-i` as the ServiceAccount and a `jq` query on the live WorkflowTemplate. Both commands fail when the Role or the token mount widens.
- Update `k8s/README.md`, `docs/SDLC.md`, `CONTRIBUTING.md` and the generated command documentation where they describe the gate pods, the gate failure or the network path.
- This change does not touch the other 18 WorkflowTemplates in `k8s/devops`. The live query of the command can read the pods of any Workflow by label when the caller has access.

## Capabilities

### New Capabilities

- `k8s-argo-late-pod-check`: the fixture and live behavior of the check command. It covers the 20 s late threshold and the event and timing output. It also covers pods with no pytest summary, and failed reads of the pod list, the event list and the log.

### Modified Capabilities

- `argo-workflow-templates`: the branch-gate exit handler check, which also runs after the Workflow deadline, its namespaced read-only Role and ServiceAccount, and the post-release cause read.

## Existing Tool Considered

`py-spy` (https://deps.dev/pypi/py-spy, MIT, last activity 2026-11-19, maintained) is the open tool of the alternatives check of 2026-12-15. It dumps the stack frames of a live Python process. It shows where pytest or a worker waits at exit and names the blocking thread or child process. It needs a live hung process. It adds no late-pod check or metric for a pod that has ended. The web searches of that check found no Kubernetes metric tool that separates the pytest summary time from the container end time. This change adds `devops k8s argo-late-pod-check` for that missing check. An agent can still use `py-spy` on a live hung pod to name the cause. Internal code deleted: none.

## Impact

- New source: `src/devops_cli/k8s/argo_late_pod.py`, `src/devops_cli/commands/k8s/argo_late_pod_check.py`.
- Changed source: `src/devops_cli/commands/k8s/__init__.py`, `src/devops_cli/k8s/cluster_plans.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`.
- New manifests: `k8s/devops/rbac-branch-gate.yaml` (ServiceAccount, Role, RoleBinding).
- Changed manifests: `k8s/devops/kustomization.yaml`, `k8s/devops/workflowtemplate-branch-gate.yaml`.
- Tests: `tests/k8s/test_argo_late_pod.py`, `tests/commands/k8s/test_k8s_argo_late_pod_check.py`.
- Documents: `k8s/README.md`, `docs/SDLC.md`, `CONTRIBUTING.md`, and the generated `docs/CLI_REFERENCE.md` and `docs/commands/k8s.md`.
- The build pull request names `Closes #9954`, because pull request grounding blocks an implement pull request that closes no issue. Acceptance 1 of the issue needs the cause of a new late pod. The agent step of the post-release read records that cause in one comment on #9954 with the marker `<!-- devops-roadmap-agent-result -->`.
- The WorkflowTemplate and the runner image reach the cluster from the same release. A gate run between the manifest sync and the runner image digest update can fail with an unknown command (`docs/CLUSTER.md:385-387`). Wait for the runner image update before a gate run.
- The exit handler adds one pod start to each gate run (see Risks in `design.md`).
- No new dependency, Secret, network policy or CronJob. Other repositories: none.

## Feasibility

- The premise is confirmed in the repository. The shard task runs `make test SHARD="$K" SHARDS="$SHARDS"` (`k8s/devops/workflowtemplate-branch-gate.yaml:371`). It finds the pytest summary with the pattern `^=+ .*(passed|failed|error).* in [0-9.]+s` (`:374`). A Python probe of the template on this checkout printed 4 pod templates and 19 pods in one run (`prep` 1, `shard` 14, `lint` 3, `join` 1). The change adds a fifth pod template, the exit handler, and a 20th pod.
- The `join` starts when every other pod has ended (`k8s/README.md:137`; `k8s/devops/workflowtemplate-branch-gate.yaml:234-241`). `podGC` removes pods only on Workflow success (`:83`).
- The exit handler runs after the deadline in Argo Workflows v4.1.7. The pod builder ignores the Workflow deadline for an exit handler pod (`workflow/controller/workflowpod.go:453`). It returns no pod for any other template when the remaining deadline is 0 or less (`:458-459`). The deadline path spares nodes of the exit handler (`workflow/controller/operator.go:1467`). The exit handler starts when the entry node ends (`workflow/controller/operator.go:503-510`). A failed exit handler fails a Workflow that succeeded (`workflow/controller/operator.go:554-562`). A live trial Workflow (`trial-exit-handler-9954-p52nh`, `activeDeadlineSeconds: 60`, 300 s sleep step, deleted after the run) proved this on the cluster: the Workflow ended `Failed` with `DeadlineExceeded` on the step pod (`main` terminated with exit code 143 at `2026-12-16T00:08:00Z`), and the `.onExit` node ran from `00:08:09Z` to `00:08:13Z` and ended `Succeeded`.
- The 10 late pods and the 208-pod wait finding are issue data. This checkout holds none of the local evidence set, so those numbers are not re-measured here.
- Design feasibility is confirmed by repository code. The Kubernetes service lists pods with a label selector (`src/devops_cli/k8s/service.py:336`), lists events (`:359`) and reads container log text with timestamps supported by the client (`:108-129`). The client falls back to the pod service account when no kubeconfig context matches (`src/devops_cli/k8s/api.py:169-224`). The runner image puts `devops` on PATH (`Dockerfile:149`). The command `env -i HOME=<tmp> ... uv run devops k8s pods --dry-run` ran without a config file. `parse_iso_utc` parses a live nanosecond local-offset log prefix (`2026-12-15T17:07:03.499586323-07:00` from the trial pod) to `2026-12-16 00:07:03.499586+00:00`.
- The projected token mount follows `k8s/devops/workflowtemplate-github-settings-drift.yaml:22-27, 189-229` and SC2 (`docs/SERVICE_PATTERNS.md:132`). Argo Workflows v4.1.7 (`k8s/README.md:116`) merges the `volumes` and `volumeMounts` of a template with `templateDefaults` by strategic merge (`workflow/controller/operator.go` `mergedTemplateDefaultsInto` in v4.1.7; `pkg/apis/workflow/v1alpha1/workflow_types.go` `Volumes` patchStrategy `merge`). So the exit handler template adds the token volume and mount and keeps the default work, home, tmp and lib volumes.
- `devops k8s argo-late-pod-check` does not exist in this checkout, as expected. The work is one pull request with no dependency.
- Tool versions used for this plan: `devops-cli 0.370.4`, `openspec 2.4.1`, `argo v4.1.7`, `kubectl v1.37.4`, `kubeconform v0.8.0`, `kube-linter 0.8.3`, on `278f66dc2`.

## Dependencies

None.
