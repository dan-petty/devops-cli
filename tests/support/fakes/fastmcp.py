"""Fake FastMCP transport runner seam for `devops mcp serve` stdio and SSE tests (#9787)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest


@dataclass(frozen=True)
class FastMCPCall:
    """One recorded `FastMCPRunner.run` call."""

    transport: str
    options: dict[str, Any] = field(default_factory=dict)


class FakeFastMCPRunner:
    """Records `FastMCPRunner.run` calls without starting a real stdio or SSE transport."""

    def __init__(self) -> None:
        self.calls: list[FastMCPCall] = []
        self.on_run: Callable[[FastMCPCall], None] | None = None

    def run(self, transport: str, **options: Any) -> None:
        call = FastMCPCall(transport=transport, options=dict(options))
        self.calls.append(call)
        if self.on_run is not None:
            self.on_run(call)


@pytest.fixture
def fastmcp_runner() -> Iterator[FakeFastMCPRunner]:
    """Install a `FakeFastMCPRunner` for the duration of a test."""
    from devops_cli.ai.mcp.server import install_fastmcp_runner, remove_fastmcp_runner

    fake = FakeFastMCPRunner()
    install_fastmcp_runner(fake)
    yield fake
    remove_fastmcp_runner()
