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

### Requirement: A failed render stops the queued renders
The renders of `collect_image_pins`, `write_application_renders` and `build_catalog` SHALL stop at the first failure: the first render that fails SHALL cancel each render that has not started, and its error SHALL be raised. This holds also while an earlier render in input order still runs.

#### Scenario: A render fails while an earlier render runs
- **WHEN** 10 Applications render in 2 workers, render 0 holds its worker, and render 1 fails
- **THEN** the call raises the error of render 1, and the last Application is never rendered
