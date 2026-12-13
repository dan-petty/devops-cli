# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: `devops gh issue triage` opens the store one time, two dispatches run at the same time, and the stop grace outlasts each role tool.
  - Verification: `$ uv run pytest -q tests/commands/test_gh_cmd.py tests/ai/mcp/test_mcp_dispatcher.py tests/ai/mcp/test_mcp_http.py -k "store_once or same_time or stop_grace"`
- [x] 1.2 Read one store in triage, set two slots, and add `CONST_MCP_SERVER_STOP_GRACE_SECONDS`.
  - Verification: `$ uv run pytest -q tests/commands/test_gh_cmd.py tests/ai/mcp/test_mcp_dispatcher.py tests/ai/mcp/test_mcp_http.py`

## 2. Manifests

- [x] 2.1 Set `terminationGracePeriodSeconds: 330`, a memory request of 512Mi and a memory limit of 1536Mi on Deployment `mcp-server`.
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 3. Documents

- [x] 3.1 Tell the slot count, the memory and the stop in docs/CLUSTER.md (MCP server).
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release reaches the cluster, call `gh_issue_view` on `/planning/mcp` alone and then next to `k8s_status`, and restart Deployment `mcp-server` while a `gh_issue_view` call runs. A second agent posts the result on #9765 in one comment. Limit: the call next to `k8s_status` takes less than 1.5 times the call alone, the call during the restart returns the issue, and Prometheus shows no OOM event of container `mcp-server`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
