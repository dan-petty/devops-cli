"""Count the render workers that the CPU quota of the container allows (#8002).

A pool of eight kustomize renders in a container with one CPU slows each render until a remote
base fetch passes the git timeout of kustomize. `os.process_cpu_count()` does not read a cgroup
CPU quota, so this module reads the quota first.
"""

from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Final

_CGROUP_ROOT: Final[Path] = Path("/sys/fs/cgroup")
_MAX_WORKERS: Final[int] = 8
_V1_UNLIMITED: Final[int] = -1


def _read_fields(path: Path) -> list[str]:
    """The whitespace-separated words of a cgroup file, or none when it cannot be read."""
    try:
        return path.read_text(encoding="utf-8").split()
    except OSError, UnicodeDecodeError:
        return []


def _cpus_of(quota: str, period: str) -> int | None:
    """The CPUs that a quota and a period allow, rounded up, or None when there is no quota."""
    try:
        quota_us, period_us = int(quota), int(period)
    except ValueError:
        return None
    if quota_us == _V1_UNLIMITED or quota_us <= 0 or period_us <= 0:
        return None
    return math.ceil(quota_us / period_us)


def _quota_cpus(cgroup_root: Path) -> int | None:
    """The CPUs of the cgroup v2 quota, else of the cgroup v1 quota, else None."""
    fields = _read_fields(cgroup_root / "cpu.max")
    if len(fields) == 2:
        cpus = _cpus_of(*fields)
        if cpus is not None:
            return cpus
    quota = _read_fields(cgroup_root / "cpu" / "cpu.cfs_quota_us")
    period = _read_fields(cgroup_root / "cpu" / "cpu.cfs_period_us")
    if len(quota) == 1 and len(period) == 1:
        return _cpus_of(quota[0], period[0])
    return None


def render_worker_count(cgroup_root: Path = _CGROUP_ROOT) -> int:
    """The number of render workers: the CPU quota of the cgroup, else the CPUs of the process,
    and at least 1 and at most 8."""
    cpus = _quota_cpus(cgroup_root)
    if cpus is None:
        cpus = os.process_cpu_count() or 1
    return max(1, min(_MAX_WORKERS, cpus))
