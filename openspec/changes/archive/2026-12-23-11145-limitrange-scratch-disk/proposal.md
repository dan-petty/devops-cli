# Proposal: #11145

## Why
21 live WorkflowTemplates in namespace `devops` mount `emptyDir` volumes with no `sizeLimit`, and no `LimitRange` exists in the namespace. A single runaway job pod can fill its node disk and trigger eviction of other pods.

## What Changes
Add `k8s/devops/limitrange.yaml` (`LimitRange/scratch-disk`) giving every container without explicit values a `defaultRequest` of `256Mi` and a `default` limit of `10Gi` for `ephemeral-storage` (no `max` because the runner Job sets 17 GiB on one container). List it in `k8s/devops/kustomization.yaml` and add pattern `ST6` to Table 6 of `docs/SERVICE_PATTERNS.md`.

## Capabilities
- `scratch-disk-limit`: default ephemeral-storage bounds for namespace `devops`.

## Impact
Every new pod in namespace `devops` gets an `ephemeral-storage` limit without modifying all 21 WorkflowTemplates. A Workflow pod with 2 containers gets 20 GiB or more, above normal job usage.

## Feasibility
Confirmed against the live cluster (`kubectl get limitrange,resourcequota -n devops` returns nothing) and `k8s/devops/kustomization.yaml`.

## Existing Tool Considered
Uses built-in Kubernetes `LimitRange`. No new tool is needed.
