"""How many renders of the Argo CD applications run at the same time (#8002), and how a failed
render ends the run (#8504).

A pool of eight kustomize renders in a container with one CPU slows each render until a remote
base fetch passes the git timeout of kustomize. `os.process_cpu_count()` does not read the cgroup
CPU quota of a container, so the count comes from `loky.cpu_count`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import Executor, Future, as_completed
from typing import Final

import loky

_MAX_RENDER_WORKERS: Final[int] = 8


def render_worker_count() -> int:
    """The CPUs that the process can use, at most 8. `loky.cpu_count` takes the least of the CPUs
    of the host, the CPU affinity and the cgroup CPU quota, and is at least 1."""
    return min(_MAX_RENDER_WORKERS, loky.cpu_count())


def map_stopping_at_failure[T, R](
    pool: Executor, function: Callable[[T], R], items: Iterable[T]
) -> list[R]:
    """The results of `function` over `items` in input order. The first render that fails cancels
    the renders that still wait in the queue, and its error is raised (#8504). `Executor.map`
    cancels them only when its iterator reaches the failed result in input order, so the queued
    renders go on while an earlier one still runs."""
    futures: list[Future[R]] = []
    try:
        futures.extend(pool.submit(function, item) for item in items)
        for future in as_completed(futures):
            future.result()
    except BaseException:
        for future in futures:
            future.cancel()
        raise
    return [future.result() for future in futures]
