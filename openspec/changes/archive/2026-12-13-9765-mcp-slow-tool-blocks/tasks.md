# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: `devops gh issue triage` opens the store one time, each server installs its own slots, two dispatches run at the same time, the wait for a slot counts against the timeout, a failed child frees its slot, and the stop grace outlasts each role tool.
  - Verification: `$ uv run pytest -q tests/commands/test_gh_cmd.py tests/commands/test_mcp_serve.py tests/commands/test_mcp_serve_stdio_and_sse.py tests/ai/mcp/test_mcp_dispatcher.py tests/ai/mcp/test_mcp_http.py -k "store_once or same_time or own_slots or no_free_slot or part_of_the_timeout or slot_back or stop_grace"`
- [x] 1.2 Read one store in triage, give the HTTP server two slots, start it through the server-start seam, put a bound on the wait for a slot, and add `CONST_MCP_SERVER_STOP_GRACE_SECONDS`.
  - Verification: `$ uv run pytest -q tests/commands/test_gh_cmd.py tests/commands/test_mcp_serve.py tests/commands/test_mcp_serve_stdio_and_sse.py tests/ai/mcp/test_mcp_dispatcher.py tests/ai/mcp/test_mcp_http.py`

## 2. Manifests

- [x] 2.1 Set `terminationGracePeriodSeconds: 330`, a preStop sleep of 5 s, a memory request of 512Mi and a memory limit of 1536Mi on Deployment `mcp-server`.
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 3. Documents

- [x] 3.1 Tell the slot count, the memory and the stop in docs/CLUSTER.md (MCP server).
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release reaches the cluster, set `ctx=$(uv run devops config get k8s.context)`, start `kubectl --context "$ctx" -n devops port-forward svc/mcp-server 18001:8001 &`, and define `call() { printf 'Authorization: Bearer %s\n' "$(uv run keyring get devops-cli mcp_token)" | curl -s -H @- -H 'Accept: application/json, text/event-stream' -H 'Content-Type: application/json' -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"tools/call\",\"params\":{\"name\":\"$1\",\"arguments\":$2}}" -o "$3" -w '%{http_code} %{time_total} ' http://127.0.0.1:18001/planning/mcp; date +%s; }`. `call gh_issue_view '{"number":9765,"repo":"dan-petty/devops-cli"}' view1.json` then prints the HTTP status, the duration and the end time, and `jq .result.isError view1.json` prints the result flag. (1) Call `gh_issue_view` 3 times alone, 3 times while `call k8s_status '{}' status.json &` runs, and 3 times while `call gh_issue_triage '{"repo":"dan-petty/devops-cli"}' triage.json &` runs, and `wait` for each background call. (2) Record the pod with `kubectl --context "$ctx" -n devops get pods -l app.kubernetes.io/name=mcp-server -o name`, start `call gh_issue_triage '{"repo":"dan-petty/devops-cli"}' rollout.json &`, 20 s later run `kubectl --context "$ctx" -n devops rollout restart deployment/mcp-server`, then run `kubectl --context "$ctx" -n devops wait --for=delete <old pod> --timeout=6m; date +%s` and `wait`. (3) Start the port-forward again, start two `gh_issue_triage` calls in the background at once, `wait`, and read `uv run devops prometheus query --json 'max(max_over_time(container_memory_working_set_bytes{namespace="devops",container="mcp-server"}[15m]))'`. (4) Read `uv run devops prometheus query --json 'sum(increase(container_oom_events_total{namespace="devops",container="mcp-server"}[1h]))'` and `uv run devops prometheus query --json 'sum(increase(container_cpu_cfs_throttled_periods_total{namespace="devops",container="mcp-server"}[1h]))'`, and stop the port-forward. A second agent posts the result on #9765 in one comment. Limit: each response is HTTP 200 and its `isError` is `false`; the median time of each group of (1) next to another call is less than 1.5 times the median time alone; the end time of the wait of (2) is after the end time of its call; the peak of (3) is less than 1300 MiB; the OOM query of (4) gives 0, and the comment gives the count of throttled CPU periods next to the times of (1); the commands print 0 characters of the token.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
