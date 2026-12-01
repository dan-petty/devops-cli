"""How many renders of the Argo CD applications run at the same time (#8002).

A pool of eight kustomize renders in a container with one CPU slows each render until a remote
base fetch passes the git timeout of kustomize. `os.process_cpu_count()` does not read the cgroup
CPU quota of a container, so the count comes from `loky.cpu_count`.
"""

from __future__ import annotations

from typing import Final

import loky

_MAX_RENDER_WORKERS: Final[int] = 8


def render_worker_count() -> int:
    """The CPUs that the process can use, at most 8. `loky.cpu_count` takes the least of the CPUs
    of the host, the CPU affinity and the cgroup CPU quota, and is at least 1."""
    return min(_MAX_RENDER_WORKERS, loky.cpu_count())
