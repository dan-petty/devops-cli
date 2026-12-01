"""Tests for the render worker count that follows the CPU quota of the container (#8002)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest


def _process_cpus(monkeypatch: pytest.MonkeyPatch, count: int | None) -> None:
    """Make `os.process_cpu_count()` answer `count`."""
    monkeypatch.setattr(os, "process_cpu_count", lambda: count)


def _write(root: Path, name: str, text: str) -> None:
    """Write one cgroup file below `root`."""
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _v1(root: Path, quota: str, period: str = "100000") -> None:
    """Write the cgroup v1 quota and period files below `root`."""
    _write(root, "cpu/cpu.cfs_quota_us", quota)
    _write(root, "cpu/cpu.cfs_period_us", period)


def test_helper_returns_a_count_from_one_through_eight(tmp_path: Path) -> None:
    from devops_cli.k8s.workers import render_worker_count

    assert 1 <= render_worker_count(cgroup_root=tmp_path) <= 8


def test_one_cpu_cgroup_v2_quota_gives_one_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.k8s.workers import render_worker_count

    _process_cpus(monkeypatch, 64)
    _write(tmp_path, "cpu.max", "100000 100000\n")
    assert render_worker_count(cgroup_root=tmp_path) == 1


def test_cgroup_v2_quota_rounds_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from devops_cli.k8s.workers import render_worker_count

    _process_cpus(monkeypatch, 64)
    _write(tmp_path, "cpu.max", "250000 100000\n")
    assert render_worker_count(cgroup_root=tmp_path) == 3


def test_cgroup_v2_quota_of_max_uses_the_process_cpu_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.k8s.workers import render_worker_count

    _process_cpus(monkeypatch, 3)
    _write(tmp_path, "cpu.max", "max 100000\n")
    assert render_worker_count(cgroup_root=tmp_path) == 3


def test_one_cpu_cgroup_v1_quota_gives_one_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.k8s.workers import render_worker_count

    _process_cpus(monkeypatch, 64)
    _v1(tmp_path, "100000")
    assert render_worker_count(cgroup_root=tmp_path) == 1


def test_cgroup_v1_quota_of_minus_one_uses_the_process_cpu_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.k8s.workers import render_worker_count

    _process_cpus(monkeypatch, 3)
    _v1(tmp_path, "-1")
    assert render_worker_count(cgroup_root=tmp_path) == 3


def test_no_cgroup_quota_uses_the_process_cpu_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.k8s.workers import render_worker_count

    _process_cpus(monkeypatch, 3)
    assert render_worker_count(cgroup_root=tmp_path) == 3


def test_no_process_cpu_count_gives_one_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.k8s.workers import render_worker_count

    _process_cpus(monkeypatch, None)
    assert render_worker_count(cgroup_root=tmp_path) == 1


def test_worker_count_stays_between_one_and_eight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.k8s.workers import render_worker_count

    _process_cpus(monkeypatch, 64)
    assert render_worker_count(cgroup_root=tmp_path) == 8
    _process_cpus(monkeypatch, 0)
    assert render_worker_count(cgroup_root=tmp_path) == 1


@pytest.mark.parametrize("text", ["garbage\n", "100000\n", "abc 100000\n", "100000 0\n", ""])
def test_malformed_cgroup_v2_file_counts_as_no_quota(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    from devops_cli.k8s.workers import render_worker_count

    _process_cpus(monkeypatch, 3)
    _write(tmp_path, "cpu.max", text)
    assert render_worker_count(cgroup_root=tmp_path) == 3


def test_malformed_cgroup_v1_file_counts_as_no_quota(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.k8s.workers import render_worker_count

    _process_cpus(monkeypatch, 3)
    _v1(tmp_path, "abc")
    assert render_worker_count(cgroup_root=tmp_path) == 3
