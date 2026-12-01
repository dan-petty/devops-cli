"""The CPU count of the host, faked for every test (#8002).

`loky.cpu_count` reads the cgroup files of the host, which the hermetic floor refuses, and its
answer differs from host to host. Each test sees 4 CPUs. A test that needs another count patches
`loky.cpu_count` itself.

The fixture holds its own patch context. A request of `monkeypatch` here would set that fixture up
before `tmp_path` in every test, so the removal of a temporary directory would run while the
patches of a test are still in place.
"""

from __future__ import annotations

from collections.abc import Iterator

import loky
import pytest


@pytest.fixture(autouse=True)
def _host_cpus() -> Iterator[None]:
    """`loky.cpu_count` answers 4."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(loky, "cpu_count", lambda: 4)
        yield
