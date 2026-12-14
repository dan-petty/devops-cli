# Tasks

## 1. Behavior

- [x] 1.1 Write the tests. In a pod, each kubectl read of `devops k8s logs` (one pod, `--follow`, the LogQL fallback) gets `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT`. A refused native read leaves the defaults to kubectl, and its debug log holds only the exception class and the HTTP status.
  - Verification: `$ uv run pytest -q tests/commands/k8s/test_k8s_logs_native.py`
- [x] 1.2 Add `CONST_K8S_IN_CLUSTER_API_SERVER_ENV`, pass it from `_run_cmd`, the `--follow` read and the LogQL fallback, use it in `src/devops_cli/tf/env.py`, and write the class and the HTTP status of the native error to the debug log.
  - Verification: `$ uv run pytest -q -n 4 tests/commands/k8s tests/k8s tests/tf tests/core`

## 2. Documents

- [x] 2.1 Name the two keys in ARCHITECTURE.md (Gh and kubectl child environment).
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release reaches the cluster, set `ctx=$(uv run devops config get k8s.context)`, start `kubectl --context "$ctx" -n devops port-forward svc/mcp-server 18001:8001 &`, and send two JSON-RPC requests with `printf 'Authorization: Bearer %s\n' "$(uv run keyring get devops-cli mcp_token)" | curl -s -H @- -H 'Accept: application/json, text/event-stream' -H 'Content-Type: application/json' -d "$body" http://127.0.0.1:18001/planning/mcp | jq -r '.result.content[0].text'`. `$body` is `{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"k8s_logs","arguments":{"pod":"no-such-pod","namespace":"devops"}}}`. The second request is the same, with `"namespace":"kube-system"` and a pod of `kube-system`. Get its name with `kubectl --context "$ctx" -n kube-system get pods -l k8s-app=kube-dns -o jsonpath='{.items[0].metadata.name}'`. kubectl reads the pod object before its logs, so a missing pod in `kube-system` would give `NotFound`. Stop the port-forward after. A second agent posts the result on #9740 in one comment. Limit: the text of the first request holds `NotFound`, the text of the second holds `Forbidden`, neither holds `localhost:8080`, and the commands print 0 characters of the token.
