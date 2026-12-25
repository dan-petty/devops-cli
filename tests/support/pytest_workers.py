"""The count of pytest-xdist workers that the free memory of this machine permits (#11400)."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Final

_GIB: Final = 1024**3
_RESERVE_BYTES: Final = 4 * _GIB
_PER_WORKER_BYTES: Final = 2 * _GIB
WORKERS_VARIABLE: Final = "PYTEST_XDIST_AUTO_NUM_WORKERS"


def worker_count(
    cpu_count: int, mem_available: int | None, cgroup_headroom: int | None, env_value: str | None
) -> int:
    """The workers of `-n logical`: one for each CPU, and at most one for each 2 GiB of the free
    memory over a reserve of 4 GiB, but at least 1.

    The variable `PYTEST_XDIST_AUTO_NUM_WORKERS` sets the count, as pytest-xdist does. With no
    `mem_available`, as on macOS, the count of the CPUs is the only limit.
    """
    if env_value is not None:
        try:
            return int(env_value)
        except ValueError:
            warnings.warn(
                f"{WORKERS_VARIABLE} is not a number: {env_value!r}. Ignoring it.", stacklevel=2
            )
    if mem_available is None:
        return max(1, cpu_count)
    free = mem_available if cgroup_headroom is None else min(mem_available, cgroup_headroom)
    return max(1, min(cpu_count, (free - _RESERVE_BYTES) // _PER_WORKER_BYTES))


def read_mem_available(path: Path = Path("/proc/meminfo")) -> int | None:
    """`MemAvailable` of `/proc/meminfo` in bytes, or None when the file does not give it."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
        return next(
            int(line.split()[1]) * 1024 for line in lines if line.startswith("MemAvailable:")
        )
    except OSError, ValueError, IndexError, StopIteration:
        return None


def _headroom_of(directory: Path) -> int | None:
    """`memory.max` minus `memory.current` of one cgroup, or None when it has no limit."""
    try:
        limit = int((directory / "memory.max").read_text(encoding="utf-8"))
        current = int((directory / "memory.current").read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    return max(0, limit - current)


def read_cgroup_headroom(
    cgroup_path: Path = Path("/proc/self/cgroup"), cgroup_root: Path = Path("/sys/fs/cgroup")
) -> int | None:
    """The smallest free memory of the cgroup v2 of this process and of its ancestors in bytes, or
    None when none of them has a limit."""
    try:
        lines = cgroup_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    relative = next((line.removeprefix("0::/") for line in lines if line.startswith("0::/")), None)
    if relative is None:
        return None
    directory = cgroup_root / relative
    visited = [path for path in (directory, *directory.parents) if path.is_relative_to(cgroup_root)]
    return min((free for path in visited if (free := _headroom_of(path)) is not None), default=None)
