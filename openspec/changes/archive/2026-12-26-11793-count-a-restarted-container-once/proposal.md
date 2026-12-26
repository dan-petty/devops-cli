# Proposal

## Why

The project review counts the memory of one Service container more than one time (#11793). A container that restarts has a second series with another `id` in the review window, and four queries add the two peaks. The memory use has a larger fault of the same kind: `sum(max_over_time(...))` adds the peak of each pod of the window, also of pods that never ran at the same time. With several rollouts each day, the review shows a use far above the limit.

## What Changes

- The saturation takes the peak of each container with `max by (pod, container)`.
- The memory use is the highest total at one time: `max_over_time(sum(max by (pod, container) (...))[<window>:5m])`.
- Both apply to the facts `prometheus.service_golden_saturation` and `prometheus.service_capacity_memory_use` of the catalog and to the same two values of the SRE section.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `roadmap-project-review-sre`: one ADDED requirement, "The Service memory counts each container one time".

## Impact

- Code: `src/devops_cli/roadmap/project_review/catalog.yaml`, `src/devops_cli/roadmap/project_review/sre_signals.py`.
- Tests: `tests/roadmap/project_review/test_review_service_memory.py`, new.
- The next weekly review shows a lower memory use, with a break against the weeks before.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

Read on the live Prometheus on 2026-12-26, namespace `devops`, range 7 days:

| Value | Result |
| :--- | ---: |
| Memory use, present query | 50,865 MiB |
| Memory use, new query | 2,166 MiB |
| Requests, limits | 3,072 MiB, 12,288 MiB |
| `roadmap-service` pods in the range | 110 |
| `roadmap-service` containers with more than one series | 2 |

The new query answers in less than 5 s for a range of 28 days. `git grep` finds no other query of `src` and `k8s` that takes a `sum` of `max_over_time` of a container metric.

## Existing Tool Considered

A subquery and `max by` of PromQL, and the step `5m` that other facts of the catalog use. The change builds no code and deletes none.
