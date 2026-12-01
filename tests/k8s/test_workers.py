"""Tests for the render worker count that follows the CPUs of the container (#8002)."""

from __future__ import annotations

import loky
import pytest


@pytest.mark.parametrize(("cpus", "workers"), [(1, 1), (2, 2), (8, 8), (64, 8)])
def test_the_render_workers_are_the_usable_cpus_and_at_most_eight(
    monkeypatch: pytest.MonkeyPatch, cpus: int, workers: int
) -> None:
    """The count follows the CPUs that `loky.cpu_count` reports, which holds the CPU quota of the
    cgroup, up to 8."""
    from devops_cli.k8s.workers import render_worker_count

    monkeypatch.setattr(loky, "cpu_count", lambda: cpus)

    assert render_worker_count() == workers
