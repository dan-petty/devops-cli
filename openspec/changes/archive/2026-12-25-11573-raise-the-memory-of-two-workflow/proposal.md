# Proposal: #11573

## Why

The container `main` of two Workflow steps came near its memory limit of 1 GiB. In the 7 days to 2026-12-25, 12:55 UTC, the step `due-review` of WorkflowTemplate `project-review` reached 953.7 MiB (93 %), and the step `metrics` of WorkflowTemplate `roadmap-metrics` reached 919.3 MiB (90 %). The owner rule of 2026-12-19 says: above 85 % of the limit, request and limit become 1.25 times the 7-day maximum, rounded up to the next 1 MiB.

## What Changes

- The step `due-review` requests 1193Mi of memory and is limited to 1193Mi.
- The step `metrics` requests 1150Mi of memory and is limited to 1150Mi.
- The step `version-review` of `project-review` keeps its size: no pod of it ran in the 7 days, so it has no measurement.

## Capabilities

### Modified Capabilities

- `devops-workload-memory`: two Workflow steps hold the size of the rule.

## Impact

- Manifests: `k8s/devops/workflowtemplate-project-review.yaml`, `k8s/devops/workflowtemplate-roadmap-metrics.yaml`.
- While a step runs, it reserves about 0.9 GiB more on its node than before. `metrics` runs every 15 minutes and `due-review` every hour, each for a short time.
- No Python behavior, setting, command, metric or prompt changes.

## Feasibility

**Premise verdict:** holds

- `test_the_step_requests_and_limits_the_memory_of_the_rule` fails on the base for both steps.

## Existing Tool Considered

Kubernetes has the tool: the memory request and limit of a container. The change sets the values and adds no code.
