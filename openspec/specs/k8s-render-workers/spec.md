# k8s-render-workers Specification

## Purpose

Define how many renders of Argo CD applications run at the same time. The count follows the CPU quota of the container and stays between 1 and 8, so a kustomize render does not pass its git limit.

## Requirements

### Requirement: A cgroup v2 quota sets the render workers
The function `render_worker_count` MUST return the ceiling of the cgroup v2 `cpu.max` quota divided by its period, bounded to 1 through 8. It MUST use the process CPU count when `cpu.max` holds `max`.

#### Scenario: A 1 CPU cgroup v2 quota
- **WHEN** The test writes `100000 100000` to `cpu.max` under a temporary cgroup root and calls `render_worker_count(cgroup_root=tmp_path)`.
- **THEN** The call returns 1.

#### Scenario: A cgroup v2 quota of max
- **WHEN** The test writes `max 100000` to `cpu.max`, patches `os.process_cpu_count` to return 3, and calls `render_worker_count(cgroup_root=tmp_path)`.
- **THEN** The call returns 3.

### Requirement: A cgroup v1 quota sets the render workers
The function `render_worker_count` MUST return the ceiling of the cgroup v1 quota divided by its period, bounded to 1 through 8. It MUST use the process CPU count when the quota is -1.

#### Scenario: A 1 CPU cgroup v1 quota
- **WHEN** The test writes `100000` to `cpu/cpu.cfs_quota_us` and `100000` to `cpu/cpu.cfs_period_us` under a temporary cgroup root and calls `render_worker_count(cgroup_root=tmp_path)`.
- **THEN** The call returns 1.

#### Scenario: A cgroup v1 quota of -1
- **WHEN** The test writes `-1` to `cpu/cpu.cfs_quota_us` and `100000` to `cpu/cpu.cfs_period_us`, patches `os.process_cpu_count` to return 3, and calls `render_worker_count(cgroup_root=tmp_path)`.
- **THEN** The call returns 3.

### Requirement: The process CPU count is the fallback
The function `render_worker_count` MUST use `os.process_cpu_count()` when no cgroup CPU quota file exists. It MUST return 1 when that call returns `None`.

#### Scenario: No cgroup quota
- **WHEN** The test uses a temporary cgroup root with no quota file, patches `os.process_cpu_count` to return 3, and calls `render_worker_count(cgroup_root=tmp_path)`.
- **THEN** The call returns 3.

#### Scenario: No process CPU count
- **WHEN** The test uses a temporary cgroup root with no quota file, patches `os.process_cpu_count` to return `None`, and calls `render_worker_count(cgroup_root=tmp_path)`.
- **THEN** The call returns 1.

### Requirement: The worker count stays between 1 and 8
The function `render_worker_count` MUST keep the worker count between 1 and 8.

#### Scenario: High and zero CPU counts
- **WHEN** The test patches `os.process_cpu_count` to return 64, then 0, with no quota file, and calls `render_worker_count(cgroup_root=tmp_path)` for each value.
- **THEN** The first call returns 8 and the second call returns 1.
