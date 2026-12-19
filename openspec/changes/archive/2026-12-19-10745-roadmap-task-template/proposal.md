# Proposal: #10745

## Why
The Service job `task` (#10743) needs a WorkflowTemplate, a lane limit and an egress path. Sizes belong in manifests (#10535).

## What Changes
Add WorkflowTemplate `roadmap-task` (250m and 512Mi requests, 2 CPU and 2Gi limits, deadline 3600, mutex and semaphore `task`), the key `task: "1"` in `roadmap-limits`, the kustomization entry, and the docs.

## Capabilities
Manifest `roadmap-task`; lane key `task`.

## Impact
No Service code changes. The template stays unused until #10743 lands. No new egress rule and no new Kubernetes grant.

## Feasibility
Read in the manifests: `roadmap-split` has the sizes, `roadmap-resolve` the deadline, and `devops-default-perimeter-egress` gives public HTTPS on TCP 443 to every pod of the namespace. The generic admission policy needs no edit.

## Existing Tool Considered
Kustomize and Argo Workflows cover the need; no code is built.
