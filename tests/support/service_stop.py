"""The error a request gets when the Service is stopping (#2753, #4563)."""

from __future__ import annotations

import pytest
from fakeredis import FakeServer

from devops_cli.exceptions import RoadmapRunError
from devops_cli.roadmap.shared_state import RequestLimits, RequestWindows
from tests.support.fakes.valkey import valkey_client_on


def stop_error() -> RoadmapRunError:
    """The error of a request that closed shared windows refuse because the window is full: the
    windows raise it, so a test holds no copy of its class or its text."""
    server = FakeServer(server_type="valkey")
    windows = RequestWindows(
        valkey_client_on(server),
        "stop-error",
        RequestLimits(per_hour=1, content_per_minute=1, content_per_hour=1),
    )
    windows.admit()
    windows.close()
    with pytest.raises(RoadmapRunError) as raised:
        windows.admit()
    return raised.value
