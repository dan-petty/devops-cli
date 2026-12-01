# Proposal

## Why

#8002: `devops k8s catalog --check` renders in a fixed pool of 8 threads. In a container with a limit of 1 CPU, the renders slow each other down and a remote base fetch can pass the 27 s git limit of kustomize. The command then fails, and an implement job spends all its repair rounds. The worker count must follow the CPUs that the process can use.

## What Changes

- Add the dependency `loky==3.7.0` and the type stub `typings/loky.pyi`.
- Add `src/devops_cli/k8s/workers.py` with `render_worker_count()`: the count of `loky.cpu_count()`, at most 8. `loky.cpu_count()` takes the least of the CPUs of the host, the CPU affinity and the cgroup CPU quota (v2 and v1), and is at least 1.
- Use `render_worker_count()` as `max_workers` of the render pools: one in `src/devops_cli/k8s/catalog.py:def build_catalog`, one in `src/devops_cli/k8s/app_render.py:def write_path_renders`, and two in `src/devops_cli/k8s/image_pins.py` (`write_application_renders` and `collect_image_pins`).
- Keep 8 workers in the pool of `src/devops_cli/k8s/image_pins.py:def resolve_image_pins`. Each resolve waits on a registry and starts no process, so a CPU quota must not make the resolve serial.
- Leave the pod template unchanged.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `k8s-render-workers`: The render workers follow the usable CPUs

### Modified Capabilities

- `k8s-image-pins`: The image pin renders follow the worker count
- `k8s-service-catalog`: The render pools follow the worker count

## Impact

- Code: `src/devops_cli/k8s/workers.py`, `src/devops_cli/k8s/catalog.py`, `src/devops_cli/k8s/app_render.py`, `src/devops_cli/k8s/image_pins.py`, `typings/loky.pyi`
- Dependencies: `pyproject.toml`, `uv.lock` (`loky` and its one dependency, `cloudpickle`)
- Tests: `tests/support/fakes/host_cpus.py`, `tests/k8s/test_workers.py`, `tests/k8s/test_k8s_catalog.py`, `tests/k8s/test_app_render.py`, `tests/k8s/test_image_pins.py`

## Feasibility

The premise holds after #8005, which gives a small runner Job 2 CPUs. A probe rendered the remote base `devops-cli//k8s/devops/dashboards?ref=v0.265.4` 8 times with `kubectl kustomize` v1.37.3 on a 16 CPU devcontainer, with `taskset` to set the CPUs and `GIT_TRACE2_EVENT` to time each git command. Each row holds two runs. The limit of kustomize is 27 s for each git command.

| CPUs | Renders at a time | Slowest git command | Time for 8 renders |
| ---: | ---: | --- | --- |
| 1 | 8 | 25.1 s, 19.5 s | 39.7 s, 34.5 s |
| 1 | 1 | 3.7 s, 7.2 s | 46.9 s, 40.3 s |
| 2 | 8 | 15.6 s, 20.6 s | 26.6 s, 22.6 s |
| 2 | 2 | 4.4 s, 9.9 s | 27.8 s, 23.8 s |
| 4 | 8 | 6.5 s, 7.3 s | 12.0 s, 15.3 s |
| 4 | 4 | 13.5 s, 4.7 s | 24.2 s, 18.1 s |

- On 1 and 2 CPUs, one render for each CPU cuts the slowest git command and costs little time. On 4 CPUs the 8 renders take less time, because a render also waits on the network.
- With `loky` 3.7.0 and a file mounted at `/sys/fs/cgroup/cpu.max` in a `python:3.14-slim-trixie` container, `os.process_cpu_count()` returned 16 for each value. `render_worker_count()` returned 1, 2 and 3 for the quotas `100000`, `200000` and `250000` of a period of `100000`, and 8 for `max`.
- On the devcontainer, `taskset -c 0,2` gave 2 workers.
- `devops k8s catalog --check` of this change, on the environment tree of an infra repository, rendered each Application on 1 CPU with 1 worker in 218 s. On 2 CPUs it took 132 s with 2 workers and 112 s with 8 workers. Each run then stopped at the coverage check of that tree, which is not part of this item.
- A limit on a cluster node is not checked. The first live check is `uv run devops k8s catalog --check --k8s-dir k8s` in a runner Job.

## Existing Tool Considered

`loky` (https://github.com/joblib/loky, BSD-3-Clause, release 3.7.0 of 2026-09-29) covers the need: `loky.cpu_count()` reads the cgroup v2 `cpu.max` file, the cgroup v1 quota and period files, and the CPU affinity. The alternatives check in the issue body gives the verdict none, and says that `joblib` gives the CPU count or affinity only. The source of `loky/backend/context.py` shows the opposite: `_cpu_count_cgroup` reads the quota. The change uses `loky` and builds no reader of cgroup files. `psutil` reads no quota. The change deletes the three `_WORKERS` constants.

## Dependencies

None.
