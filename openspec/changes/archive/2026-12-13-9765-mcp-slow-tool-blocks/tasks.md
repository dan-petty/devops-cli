# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: `devops gh issue triage` opens the store one time, the HTTP server installs two slots, two dispatches run at the same time, the wait for a slot counts against the timeout, and the stop grace outlasts each role tool.
  - Verification: `$ uv run pytest -q tests/commands/test_gh_cmd.py tests/ai/mcp/test_mcp_dispatcher.py tests/ai/mcp/test_mcp_http.py -k "store_once or http_slots or same_time or no_free_slot or part_of_the_timeout or stop_grace"`
- [x] 1.2 Read one store in triage, give the HTTP server two slots, put a bound on the wait for a slot, and add `CONST_MCP_SERVER_STOP_GRACE_SECONDS`.
  - Verification: `$ uv run pytest -q tests/commands/test_gh_cmd.py tests/ai/mcp/test_mcp_dispatcher.py tests/ai/mcp/test_mcp_http.py`

## 2. Manifests

- [x] 2.1 Set `terminationGracePeriodSeconds: 330`, a memory request of 512Mi and a memory limit of 1536Mi on Deployment `mcp-server`.
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 3. Documents

- [x] 3.1 Tell the slot count, the memory and the stop in docs/CLUSTER.md (MCP server).
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release reaches the cluster, run `kubectl -n devops port-forward svc/mcp-server 18001:8001`, and send each JSON-RPC `tools/call` request to `http://127.0.0.1:18001/planning/mcp` with `printf 'Authorization: Bearer %s\n' "$(uv run keyring get devops-cli mcp_token)" | curl -s -H @- -H 'Accept: application/json, text/event-stream' -H 'Content-Type: application/json' -d "$body" -o "$out" -w '%{http_code} %{time_total}\n'`. (1) Send `gh_issue_view` 3 times alone, then 3 times while a `gh_issue_triage` request runs. (2) Start a `gh_issue_triage` request, and 20 s later run `kubectl -n devops delete pod -l app.kubernetes.io/name=mcp-server --wait=false`. A second agent posts the result on #9765 in one comment. Limit: each response is HTTP 200 with `isError` false; the median time next to `gh_issue_triage` is less than 1.5 times the median time alone; the old pod stops only after the response of (2); Prometheus shows no OOM event of container `mcp-server`; the commands print 0 characters of the token.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
