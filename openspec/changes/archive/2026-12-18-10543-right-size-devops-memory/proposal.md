# Proposal: #10543

## Why
The same table as #10540, filed from dan-petty/homelab#1756: the `devops` workloads hold more memory than their 7-day maximum use.

## What Changes
The change of #10540 delivers it: one pull request sets the memory of `browser-relay`, `mcp-server` and `valkey-roadmap`.

## Capabilities
Modified capability: `devops-workload-memory`.

## Impact
See the archived change of #10540.

## Feasibility
The rendered manifests hold the values of the table, and kubeconform and kube-linter pass.

## Existing Tool Considered
Robusta KRR gives the 7-day peaks. No new tool is needed.
