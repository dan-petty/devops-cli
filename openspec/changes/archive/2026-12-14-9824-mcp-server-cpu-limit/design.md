# Design

## Decisions

- **One core for each slot.** `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` is 2, so the limit is 2 cores. A child start takes about 2.3 s of CPU, so 2 children that start at once need 2 cores to start as fast as one child alone.
- **Keep the request at 100m.** The server is idle most of the time. A higher request would hold node CPU that the pod does not use.
- **Measure again after the release.** The live scenario of `mcp-dispatch` runs again, and the result gives the throttled CFS periods next to the times.

## Rejected alternatives

- **No CPU limit.** The other workloads of namespace `devops` set a CPU limit, and a pod with no limit can take all CPU of the node. The homelab puts stability before speed.
- **One slot again.** One slow call then holds back each other client, which #9765 fixed.
