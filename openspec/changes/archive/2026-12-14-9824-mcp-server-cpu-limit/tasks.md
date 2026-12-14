# Tasks

## 1. Manifest

- [x] 1.1 Set the CPU limit of container `mcp-server` to 2 cores, and give the reason in the comment of the resources block.
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 2. Documents

- [x] 2.1 Give the CPU limit and its reason in docs/CLUSTER.md (MCP server), next to the memory limit.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release reaches the cluster, run step (1) of the follow-up of #9765 (`openspec/changes/archive/2026-12-13-9765-mcp-slow-tool-blocks/tasks.md`) again. Use `date +%s.%N`, and write the output files under `.data/agent/`. Read `uv run devops prometheus query --json 'sum(increase(container_cpu_cfs_throttled_periods_total{namespace="devops",container="mcp-server"}[15m]))'` at the end. A second agent posts the result on #9824 in one comment. Limit: each response is HTTP 200 and its `isError` is `false`; the median time of each group next to another call is less than 1.5 times the median time alone; the comment gives the throttled periods next to the times; the commands print 0 characters of the token.
