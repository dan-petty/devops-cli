# k8s-render-workers Specification

## Purpose

Define how many renders of Argo CD applications run at the same time. The count follows the CPUs that the process can use, also under a CPU quota, so a kustomize render does not pass its git limit.

## Requirements

### Requirement: The render workers follow the usable CPUs
The function `render_worker_count` MUST return the count of `loky.cpu_count()`, which holds the cgroup CPU quota and the CPU affinity of the process, and MUST return 8 when that count is higher.

#### Scenario: A process with 1 usable CPU
- **WHEN** The test patches `loky.cpu_count` to return 1 and calls `render_worker_count()`.
- **THEN** The call returns 1.

#### Scenario: A process with 64 usable CPUs
- **WHEN** The test patches `loky.cpu_count` to return 64 and calls `render_worker_count()`.
- **THEN** The call returns 8.
