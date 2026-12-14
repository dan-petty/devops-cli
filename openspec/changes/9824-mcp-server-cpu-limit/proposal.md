# Proposal: #9824

## Why

Since #9765, the MCP server runs 2 command slots on the streamable-http transport. Its container keeps a CPU limit of 1 core. Each tool call starts a `devops` child, and a child start takes about 2.3 s of CPU. When 2 children start at the same time, the CFS quota throttles the container. The post-release check of #9765 on v0.342.8 then failed one limit: next to another call, `gh_issue_view` took 1.61 and 1.51 times its time alone, and the limit is 1.5 times. In the check window, 674 of 5059 CFS periods were throttled (13%). In the 30 minutes before, 14 were.

## What Changes

- The `mcp-server` container gets a CPU limit of 2 cores, 1 for each slot. The request stays at 100m.
- The comment of the resources block and docs/CLUSTER.md give the reason.
- The requirement "The HTTP server runs two commands at the same time" states that each slot gets one core. Its live scenario also reports the throttled CFS periods.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `mcp-dispatch`: each slot of the HTTP server gets one CPU core.

## Impact

- `k8s/devops/mcp-server/deployment.yaml` and docs/CLUSTER.md.
- The node of the pod has 16 allocatable cores, with 59% requested on 2026-12-14. The scheduler reads the request, so the higher limit does not change scheduling. The pod can use 1 more core when 2 children start at once.

## Feasibility

Read on 2026-12-14:

- The live Deployment `mcp-server` has `limits.cpu: "1"` and `requests.cpu: 100m`.
- Prometheus gave the throttled periods above for container `mcp-server` in namespace `devops`. The highest 1-minute CPU rate in the check window was 0.58 cores, so the throttling comes from short bursts at the limit.
- The check of #9765 (issuecomment-7684005321) gave the times above, and the server did not block.

## Existing Tool Considered

Kubernetes CPU limits and the CFS quota are the tool. The change sets one value of the manifest, and adds no code. Cost: about 30k tokens and 30 minutes, most of it for the measurement.
