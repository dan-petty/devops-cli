# Proposal: #9765

## Why

The MCP server runs one tool command at a time (`DEFAULT_MCP_MAX_CONCURRENT_COMMANDS = 1`), and every role endpoint shares that slot. So one slow call holds back every other call, and Open WebUI, the client of the planning endpoint, waits. `gh_issue_triage`, which every job role holds, took 287 s in the pod and 344.5 s on a workstation, because `devops gh issue triage` opens the roadmap store two times, and each store lists every issue of the repository. Deployment `mcp-server` sets no `terminationGracePeriodSeconds`, so Kubernetes kills the pod 30 s after SIGTERM, while a role tool can run for up to 300 s: a rollout cut a call in flight with `RemoteProtocolError`.

## What Changes

- `devops gh issue triage` reads the audit and the counts from one roadmap store.
- New default `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` (2): `devops mcp serve --transport streamable-http` runs two tool commands at the same time. The stdio server keeps one slot (`DEFAULT_MCP_MAX_CONCURRENT_COMMANDS`).
- A call waits for a slot for at most its timeout, and its child gets the part of the timeout that the wait left. When no slot is free within the timeout, the call returns exit code 124.
- New constants `CONST_MCP_SERVER_STOP_GRACE_SECONDS` (330) and `CONST_MCP_SERVER_PRESTOP_SLEEP_SECONDS` (5). Deployment `mcp-server` sets `terminationGracePeriodSeconds: 330` and a preStop sleep of 5 s, and a test keeps the grace longer than the preStop sleep, the timeout of each role tool and the stop of a timed-out child together.
- Deployment `mcp-server` requests 512Mi of memory, more than the server holds when it waits (about 355 MiB), and its memory limit becomes 1536Mi, which holds the server and two tool children.
- docs/CLUSTER.md (MCP server) tells the slot count, the memory and the stop.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `mcp-dispatch`: the HTTP server runs two commands at the same time, and the wait for a slot counts against the timeout of the call.
- `mcp-role-server`: the pod stops after the calls in flight.
- `gh-issues-view`: triage reads one roadmap store.

## Impact

- `src/devops_cli/commands/gh.py`, `src/devops_cli/ai/mcp/dispatcher.py`, `src/devops_cli/ai/mcp/server.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/config/constants.py`, `k8s/devops/mcp-server/deployment.yaml`, docs/CLUSTER.md, and the tests of the dispatcher, the HTTP server and the gh command. The change fits one pull request.
- The stdio server on a workstation keeps one slot: there, two tool commands can race on `.git/index.lock` and on the config file (#8518).
- After the release, the pod takes up to 330 s to stop when a call is in flight. A pod with no call in flight stops after the preStop sleep of 5 s, because each endpoint is stateless and answers in JSON, so no stream stays open.

## Feasibility

Read on 2026-12-13:

- `devops prometheus query` of `container_memory_working_set_bytes` of container `mcp-server` over 3 days: about 355 MiB when the pod waits, a highest peak of 750 MiB (a `gh_issue_triage` call), 0 OOM events, and a CPU peak of 0.4 core.
- The peak RSS of one child on a workstation: `gh issue view` 151 MiB, `k8s status` 200 MiB, `gh issue triage` 399 MiB (344.5 s, two stores). With one store, `gh issue triage` takes 153.4 s and 391 MiB.
- The pod has `readOnlyRootFilesystem: true`, its config is the read-only ConfigMap mount `/config`, and the image holds no git work tree, so the race on `.git/index.lock` and on the config file that kept one slot (#8518) does not occur in the pod.
- PID 1 is `tini`, which sends SIGTERM to the server only. uvicorn then takes no new request and waits for the requests in flight, and each tool child runs until its call ends.
- The node of the pod has 58 GiB of allocatable memory and uses 41% (`kubectl top node`).

## Existing Tool Considered

Kubernetes `terminationGracePeriodSeconds` and the graceful shutdown of uvicorn give the stop, and `threading.BoundedSemaphore` gives the slots. The change sets their values and builds no new mechanism. A cache of the triage result was rejected: the one-store fix removes the double read, and the second slot keeps a slow call from holding back other clients.
