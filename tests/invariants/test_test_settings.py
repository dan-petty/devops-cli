"""The settings of the test suite that no test can show by starting a process (#2173)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support import pytest_workers
from tests.support.check_test_settings import check_test_settings
from tests.support.pytest_workers import (
    WORKERS_VARIABLE,
    read_cgroup_headroom,
    read_mem_available,
    worker_count,
)

GIB = 1024**3

# The first lines of `/proc/meminfo` of a workstation.
_MEMINFO = """MemTotal:       65565916 kB
MemFree:        11710864 kB
MemAvailable:   24558348 kB
Buffers:         1890456 kB
Cached:         12650596 kB
"""


def test_the_timeout_and_the_environment_of_the_test_suite_are_set() -> None:
    """`pyproject.toml` bounds each test and `tests/conftest.py` sets the hermetic environment.
    The check ran as the `test-settings` row of the quality gate."""
    assert check_test_settings() == 0


def _cgroup(directory: Path, limit: str, current: int) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "memory.max").write_text(f"{limit}\n", encoding="utf-8")
    (directory / "memory.current").write_text(f"{current}\n", encoding="utf-8")


@pytest.mark.parametrize(("free_gib", "expected"), [(64, 16), (20, 8), (3, 1)])
def test_the_free_memory_limits_the_workers(free_gib: int, expected: int) -> None:
    assert worker_count(16, free_gib * GIB, None, None) == expected


@pytest.mark.parametrize(
    ("free_gib", "headroom_gib", "expected"), [(64, 12, 4), (12, 64, 4), (3, 64, 1)]
)
def test_the_smaller_of_the_machine_and_the_cgroup_limits_the_workers(
    free_gib: int, headroom_gib: int, expected: int
) -> None:
    assert worker_count(16, free_gib * GIB, headroom_gib * GIB, None) == expected


@pytest.mark.parametrize("free", [64 * GIB, 3 * GIB, None])
def test_the_variable_of_xdist_sets_the_workers(free: int | None) -> None:
    assert worker_count(16, free, None, "6") == 6


def test_a_variable_that_is_no_number_gives_a_warning_and_the_memory_rule() -> None:
    with pytest.warns(UserWarning, match=WORKERS_VARIABLE):
        assert worker_count(16, 20 * GIB, None, "six") == 8


def test_the_cpus_limit_the_workers_when_the_free_memory_is_not_known() -> None:
    assert worker_count(8, None, None, None) == 8


def test_the_free_memory_comes_from_meminfo(tmp_path: Path) -> None:
    path = tmp_path / "meminfo"
    assert read_mem_available(path) is None
    path.write_text(_MEMINFO, encoding="utf-8")
    assert read_mem_available(path) == 24558348 * 1024


@pytest.mark.parametrize(
    ("root", "parent", "own", "expected"),
    [
        ((32, 4), (16, 4), (8, 6), 2),
        ((32, 4), (8, 6), (16, 4), 2),
        ((8, 6), (32, 4), (16, 4), 2),
    ],
    ids=["own cgroup", "parent", "root"],
)
def test_the_smallest_headroom_of_the_cgroup_and_its_ancestors_counts(
    tmp_path: Path,
    root: tuple[int, int],
    parent: tuple[int, int],
    own: tuple[int, int],
    expected: int,
) -> None:
    top = tmp_path / "root"
    for directory, (limit, current) in (
        (top, root),
        (top / "user.slice", parent),
        (top / "user.slice/session-1.scope", own),
    ):
        _cgroup(directory, str(limit * GIB), current * GIB)
    path = tmp_path / "cgroup"
    path.write_text("0::/user.slice/session-1.scope\n", encoding="utf-8")
    assert read_cgroup_headroom(path, top) == expected * GIB


def test_a_cgroup_with_no_limit_gives_no_headroom(tmp_path: Path) -> None:
    path = tmp_path / "cgroup"
    assert read_cgroup_headroom(path, tmp_path) is None
    path.write_text("4:memory:/a\n", encoding="utf-8")
    assert read_cgroup_headroom(path, tmp_path) is None
    path.write_text("0::/a\n", encoding="utf-8")
    assert read_cgroup_headroom(path, tmp_path) is None
    _cgroup(tmp_path / "a", "max", GIB)
    assert read_cgroup_headroom(path, tmp_path) is None


def test_the_hook_of_the_suite_uses_the_free_memory(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`-n logical` asks this hook. The hook of pytest-xdist would answer the count of the CPUs."""
    monkeypatch.delenv(WORKERS_VARIABLE, raising=False)
    monkeypatch.setattr("os.process_cpu_count", lambda: 16)
    monkeypatch.setattr(pytest_workers, "read_mem_available", lambda: 64 * GIB)
    monkeypatch.setattr(pytest_workers, "read_cgroup_headroom", lambda: 10 * GIB)
    ask = request.config.hook.pytest_xdist_auto_num_workers
    assert ask(config=request.config) == 3
    monkeypatch.setattr(pytest_workers, "read_mem_available", lambda: 8 * GIB)
    assert ask(config=request.config) == 2
    monkeypatch.setenv(WORKERS_VARIABLE, "6")
    assert ask(config=request.config) == 6
