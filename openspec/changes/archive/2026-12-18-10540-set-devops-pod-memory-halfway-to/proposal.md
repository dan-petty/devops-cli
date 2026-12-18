# Proposal: #10540

## Why
The memory requests and limits of the `devops` workloads are larger than their 7-day maximum use. The owner asked to set each value halfway between the maximum and the value now (dan-petty/homelab#1756). #10543 asks for the same 4 workloads.

## What Changes
Set the memory of `browser-relay`, `mcp-server` and `valkey-roadmap` (containers `valkey` and `exporter`) as in the table of #10543. Keep `roadmap-service`. State the new limit of `mcp-server` in `docs/CLUSTER.md`.

## Capabilities
New capability: `devops-workload-memory`.

## Impact
Pods of these workloads restart once at the rollout. The cluster frees about 0.2 GiB of memory requests.

## Feasibility
`kubectl kustomize k8s/devops/valkey-roadmap` renders the new values. kubeconform and kube-linter pass.

## Existing Tool Considered
Robusta KRR gives the 7-day peaks. The values come from the table of #1756, so the change needs no new tool.
