# Proposal: #9954

## Why

Trial runs of the `branch-gate` Workflow show shard pods that end long after their script wrote its result. 10 of 112 shard pods ended 21 to 425 s after the script wrote the result file, and one shard (`branch-gate-trial-j6qf5`) ran until the 900 s deadline (`k8s/devops/workflowtemplate-branch-gate.yaml:77`; issue body). Each late pod adds its delay to the gate run time; the gate goal is a mean of 300 s or less (#9756).

The delay is in the end of the `main` container, not in the Argo `wait` container. The issue reply of 2026-12-14 reports that the `wait` container ended at most 16 s after the `main` container in all 208 trial pods, and that the pod that reached the deadline hung in `main`: its log holds `1984 passed in 124.67s` and then no output until the kubelet event `DeadlineExceeded`. The cause of the other 9 late pods is unknown until one new late pod is read with its pod events and container times.

No check or metric shows a late pod today. A successful Workflow deletes its pods with `podGC: OnWorkflowSuccess` (`k8s/devops/workflowtemplate-branch-gate.yaml:83`), and the issue notes that other Argo Workflows of the cluster may have the same delay.

## What Changes

- Add the read-only command `devops k8s argo-late-pod-check`. It finds the last pytest summary in a timestamped `main` container log, compares its time with the main container `terminated.finishedAt` time from the pod status, and reports each delay above 20 s, with the pod name, main container start and finish times, timing and the pod events.
- The command accepts offline fixtures (`--pod-json`, `--events-json`, `--log-file`) and a live query (`--namespace`, `--workflow`, `--since`). The live query reads pods with the label selector `workflows.argoproj.io/workflow=<workflow>`, their events, and their timestamped `main` container logs through the existing Kubernetes service.
- In WorkflowTemplate `branch-gate`, the join pod runs the command for its own Workflow before it reports the join group. The gate fails when the command finds a late pod. The join pod runs after every check pod has ended and before `podGC` deletes the pods of a successful Workflow (`k8s/README.md:137`; `k8s/devops/workflowtemplate-branch-gate.yaml:234-241, 476-546`).
- Add `k8s/devops/rbac-branch-gate.yaml` with ServiceAccount `branch-gate`, a namespaced read-only Role for `pods`, `pods/log` and `events`, and its RoleBinding. WorkflowTemplate `branch-gate` uses ServiceAccount `branch-gate`; only the join pod mounts a projected token, at `/var/run/secrets/kubernetes.io/serviceaccount`. Other pods mount no token.
- Add a post-release read for an agent: after the next run that reports a late pod, the agent runs the command while the failed Workflow keeps its pods (1 h `ttlStrategy`, `k8s/devops/workflowtemplate-branch-gate.yaml:79`) and names the cause in the issue.
- Update `k8s/README.md`, `docs/SDLC.md`, `CONTRIBUTING.md` and the generated command documentation where they describe the join pod, the gate failure or the network path.
- This change does not touch the other 18 WorkflowTemplates in `k8s/devops`; the command's live query can read any Workflow's pods by label when the caller has access.

## Capabilities

### New Capabilities

- `k8s-argo-late-pod-check`: the check command's fixture and live behavior, its 20 s late threshold, its event and timing output, and its handling of pods with no pytest summary and failed reads.

### Modified Capabilities

- `argo-workflow-templates`: the branch-gate join pod check with read-only access, its namespaced Role and ServiceAccount, and the post-release cause read.

## Existing Tool Considered

`py-spy` (https://deps.dev/pypi/py-spy, MIT, last activity 2026-11-19, maintained) is the open tool of the alternatives check of 2026-12-15. It dumps the stack frames of a live Python process, shows where pytest or a worker waits at exit, and names the blocking thread or child process. It needs a live hung process and adds no late-pod check or metric for a pod that has ended. The web searches of that check found no Kubernetes metric tool that separates the pytest summary time from the container end time. This change adds `devops k8s argo-late-pod-check` for that missing check; an agent can still use `py-spy` on a live hung pod to name the cause.

## Impact

- New source: `src/devops_cli/k8s/argo_late_pod.py`, `src/devops_cli/commands/k8s/argo_late_pod_check.py`.
- Changed source: `src/devops_cli/commands/k8s/__init__.py`, `src/devops_cli/k8s/cluster_plans.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`.
- New manifests: `k8s/devops/rbac-branch-gate.yaml` (ServiceAccount, Role, RoleBinding).
- Changed manifests: `k8s/devops/kustomization.yaml`, `k8s/devops/workflowtemplate-branch-gate.yaml`.
- Tests: `tests/k8s/test_argo_late_pod.py`, `tests/commands/k8s/test_k8s_argo_late_pod_check.py`.
- Documents: `k8s/README.md`, `docs/SDLC.md`, `CONTRIBUTING.md`, and the generated `docs/CLI_REFERENCE.md` and `docs/commands/k8s.md`.
- The WorkflowTemplate and the runner image reach the cluster from the same release; a gate run between the manifest sync and the runner image digest update can fail with an unknown command (`docs/CLUSTER.md:385-387`). Wait for the runner image update before a gate run.
- No new dependency, Secret, network policy or CronJob. Other repositories: none.

## Feasibility

- The premise is confirmed in the repository. The shard task runs `make test SHARD="$K" SHARDS="$SHARDS"` (`k8s/devops/workflowtemplate-branch-gate.yaml:371`) and finds the pytest summary with the pattern `^=+ .*(passed|failed|error).* in [0-9.]+s` (`:374`). A Python probe of the template on this checkout printed 4 pod templates and 19 pods in one run (`prep` 1, `shard` 14, `lint` 3, `join` 1). The join starts when every other pod has ended (`k8s/README.md:137`; `k8s/devops/workflowtemplate-branch-gate.yaml:234-241`) and `podGC` removes pods only on Workflow success (`:83`).
- The 10 late pods and the 208-pod wait finding are issue data; this checkout holds none of the local evidence set, so those numbers are not re-measured here.
- Design feasibility is confirmed by repository code: the Kubernetes service already lists pods with a label selector (`src/devops_cli/k8s/service.py:336`), lists events (`:359`) and reads container log text with timestamps supported by the client (`:108-129`); the client falls back to the pod service account when no kubeconfig context matches (`src/devops_cli/k8s/api.py:169-224`). The runner image puts `devops` on PATH (`Dockerfile:149`), and `env -i HOME=<tmp> ... uv run devops k8s pods --dry-run` ran without a config file.
- The join pod's projected token mounting follows `k8s/devops/workflowtemplate-github-settings-drift.yaml:22-27, 189-231` and SC2 (`docs/SERVICE_PATTERNS.md:132`). Argo Workflows v4.1.7 (`k8s/README.md:116`) merges a template's `volumes` and `volumeMounts` with `templateDefaults` by strategic merge (`workflow/controller/operator.go` `mergedTemplateDefaultsInto` in v4.1.7; `pkg/apis/workflow/v1alpha1/workflow_types.go` `Volumes` patchStrategy `merge`), so the join template adds the token volume and mount without losing the default work, home, tmp and lib volumes.
- `devops k8s argo-late-pod-check` does not exist in this checkout, as expected. The work is one pull request with no dependency.
- Tool versions used for this plan: `devops-cli 0.370.4`, `openspec 2.4.1`, `argo v4.1.7`, `kubectl v1.37.4`, `kubeconform v0.8.0`, `kube-linter 0.8.3`, on `278f66dc2`.

## Dependencies

None.
