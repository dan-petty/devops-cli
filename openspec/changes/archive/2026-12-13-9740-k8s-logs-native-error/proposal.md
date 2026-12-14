# Proposal: #9740

## Why

In the MCP server pod, the tool `k8s_logs` printed `dial tcp [::1]:8080: connect: connection refused` on 2026-12-13, while the real cause was HTTP 403: the ServiceAccount had no `get` on `pods/log` (#9732 added it). `devops k8s logs <pod>` first reads the logs through the native client. When that read fails, it runs `kubectl logs`. kubectl uses the ServiceAccount of a pod when there is no kubeconfig, but only when it gets `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT`. `run_subprocess` gives a child only the allowed keys of the environment, and these two are not among them. So kubectl had no cluster, tried `localhost:8080`, and hid the cause.

The issue proposed to report the native error and run no kubectl. Reviews O and P of the first head showed that this breaks two cases on a workstation that exit 0 today. For a pod with two containers and no `--container`, kubectl picks the default container, but the native read gets 400. For a call with no `--namespace`, kubectl uses the namespace of the context, but the native read uses `default`.

## What Changes

- New constant `CONST_K8S_IN_CLUSTER_API_SERVER_ENV` holds `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT`. `src/devops_cli/tf/env.py` uses it in place of its own tuple (#9323).
- The runner of the `devops k8s` commands (`_run_cmd`), the `--follow` read and the kubectl fallback of a LogQL query pass both keys to their child, so kubectl reaches the API server of the pod and gives its own error.
- `devops k8s logs <pod>` keeps the native read and the kubectl fallback, and writes the class and the HTTP status of the native error to the debug log.
- ARCHITECTURE.md (Gh and kubectl child environment) names the two keys.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-logs`: the kubectl reads of a pod reach its API server.

## Impact

- `src/devops_cli/config/constants.py`, `src/devops_cli/tf/env.py`, `src/devops_cli/commands/k8s/cluster_runtime.py`, `src/devops_cli/commands/k8s/cluster_context.py`, `src/devops_cli/k8s/logql.py`, ARCHITECTURE.md and a new test file `tests/commands/k8s/test_k8s_logs_native.py`.
- In a pod with no kubeconfig, each kubectl or helm command of `_run_cmd` now reaches the cluster of the pod. So does each kubectl read of `devops k8s logs`. Other kubectl calls, such as those of `devops k8s` networking commands, do not get the keys.
- In a pod that mounts a ServiceAccount token, the keys also set the default namespace of kubectl to the namespace of the pod. This occurs when the kubeconfig context names no namespace. Today only the MCP server pod mounts a token, and it has no kubeconfig.
- Outside a pod, the two keys are not set, and nothing changes.
- Neither key holds a credential: kubectl reads the token of the ServiceAccount from its file.

## Feasibility

Read on 2026-12-13:

- `DEFAULT_ALLOWED_ENV_VARS` and `DEFAULT_ALLOWED_ENV_PREFIXES` in `src/devops_cli/core/process.py` do not hold `KUBERNETES_SERVICE_HOST` or `KUBERNETES_SERVICE_PORT`, and `_run_cmd` passes no `extra_allowed_env`.
- The MCP dispatcher gives its `devops` child the full environment. So the native client of that child loads the ServiceAccount, and its read got the 403. Review P of the first head confirmed this with a model of the real client.
- `src/devops_cli/tf/env.py` already passes the two keys to OpenTofu for the in-cluster backend (#9323).
- The RoleBinding `devops/mcp-server-pod-logs` gives `pods/log` only in namespace `devops`, which is the namespace that kubectl takes from the ServiceAccount when a call names none.

## Existing Tool Considered

kubectl itself: its in-cluster configuration (client-go `rest.InClusterConfig`) gives the default container, the namespace of the ServiceAccount and a clear error. The change passes the two keys that it reads and builds no copy of its defaults. Cost: about 30k tokens and 40 minutes.
