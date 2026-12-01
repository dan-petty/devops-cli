"""The CPU count of the host, faked for every test (#8002).

`loky.cpu_count` reads the cgroup files of the host, which the hermetic floor refuses, and its
answer differs from host to host. Each test sees 4 CPUs. A test that needs another count patches
`loky.cpu_count` itself.
"""

from __future__ import annotations

import loky
import pytest


@pytest.fixture(autouse=True)
def _host_cpus(monkeypatch: pytest.MonkeyPatch) -> None:
    """`loky.cpu_count` answers 4."""
    monkeypatch.setattr(loky, "cpu_count", lambda: 4)
