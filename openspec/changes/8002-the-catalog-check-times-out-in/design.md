# Design

## Decisions

- **Put `render_worker_count(cgroup_root=...)` in the new module `src/devops_cli/k8s/workers.py`, with the default root `/sys/fs/cgroup`.**: Three modules need the same function. A separate module avoids an import cycle and gives one test target.
- **Read the cgroup v2 `cpu.max` file first, then the cgroup v1 quota and period files, then `os.process_cpu_count()`. Return the ceiling of quota divided by period, bounded to 1 through 8. Return 1 when the process CPU count is `None` or 0.**: The result is 1 for a limit of 1 CPU, and the helper still works outside a container.
- **Use the helper in the catalog, app render and image pin pools, and remove the three `_WORKERS` constants.**: One source of truth removes the same fan-out risk from each render command.
- **Do not set `PYTHON_CPU_COUNT` in the pod template.**: The helper reads the cgroup quota in code. A unit test proves it offline and no manifest change is needed.

## Rejected alternatives

- **Keep the fixed pool of 8 threads.**: src/devops_cli/k8s/catalog.py:58:`_WORKERS: Final[int] = 8`. The issue measures 25.3 s to 26.8 s for each of 8 parallel renders on 1 CPU, at the 27 s limit of kustomize.
- **Use only `os.process_cpu_count()`.**: The issue states that `os.process_cpu_count()` does not read a cgroup CPU quota. The helper keeps it only as the fallback.
- **Keep the helper in the catalog module or copy it into each module.**: src/devops_cli/k8s/catalog.py:`from devops_cli.k8s.image_pins import application_chart_commands, application_renders` shows that image pins importing the catalog makes a cycle. Three copies drift: `_WORKERS` is already defined three times, at src/devops_cli/k8s/app_render.py:43, src/devops_cli/k8s/catalog.py:58 and src/devops_cli/k8s/image_pins.py:88.
- **Set `PYTHON_CPU_COUNT` from `limits.cpu` in the pod template.**: It needs a manifest change and a live check, and it copies the cgroup value. The Proposed design block of the issue rejects it for the same reason.

## Security

The helper reads only cgroup quota files under `/sys/fs/cgroup`, and no secret or network data crosses a trust boundary. The change adds no egress rule and loosens no control. A person confirms that fewer workers do not hide a failed render. The tests in `tests/k8s/test_workers.py` fail when a bound or a fallback of `render_worker_count` breaks.
