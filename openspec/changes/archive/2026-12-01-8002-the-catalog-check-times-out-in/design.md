# Design

## Decisions

- **Count the CPUs with `loky.cpu_count()`.**: It is the maintained library that reads the cgroup CPU quota. It replaces the `cgroup_root` argument and the file parser of the issue, because AGENTS.md puts an open tool before our own code.
- **Put `render_worker_count()` in the module `src/devops_cli/k8s/workers.py`, bounded to 8.**: Three modules need the same bound, and the catalog imports the image pins, so the image pins cannot import the catalog.
- **Size the four render pools by the helper. Keep 8 workers in the resolve pool, as `_RESOLVE_WORKERS`.**: A render starts `kubectl`, `git` or `helm`. A resolve sends HTTP requests to a registry only.
- **Fake `loky.cpu_count` for every test in `tests/support/fakes/host_cpus.py`.**: `loky` reads the cgroup files of the host, the hermetic floor refuses that read, and the tests of `tests/k8s/` and `tests/commands/k8s/` run render pools. The floor does not change.

## Rejected alternatives

- **Keep the fixed pool of 8 threads, because #8005 gives a small runner Job 2 CPUs.**: A probe on 2 CPUs with 8 renders gave a git command of 20.6 s against the limit of 27 s, on a machine that is faster than a node. With 2 renders it gave 9.9 s.
- **Read the cgroup files in our own module.**: `loky/backend/context.py:def _cpu_count_cgroup` does it. A copy needs its own parser, tests and an exception for `/sys/fs/cgroup` in `tests/support/host_paths.py`.
- **Use only `os.process_cpu_count()`.**: It returned 16 in a container whose `cpu.max` held `100000 100000`.
- **Set `PYTHON_CPU_COUNT` from `limits.cpu` in the pod template.**: It covers only the pods that set it, and `src/devops_cli/roadmap/implement/implement_shell.py` passes only `UV_PYTHON` and `PYTEST_XDIST_AUTO_NUM_WORKERS` to the commands of an implement step.
- **Size the resolve pool by the helper too.**: In a container with 1 CPU, each registry read then waits for the one before it.

## Security

`loky.cpu_count()` reads cgroup files and the CPU affinity of the process, and no secret or network data crosses a trust boundary. The change adds no egress rule and loosens no control. `loky` adds two packages to the lock, which the dependency checks of `devops ci` read.
