"""Tests for the Terraform cost tool of the MCP server.

The tool hands one `devops` command line to the dispatcher, and `mcp_dispatcher` records it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.ai.mcp.server import tf_cost_breakdown
from tests.support.fakes.mcp_dispatcher import DispatcherFake


def test_tf_cost_breakdown_tool_returns_json(
    mcp_dispatcher: DispatcherFake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The tool hands the breakdown command to the dispatcher and returns its reply.

    The JSON of `devops tf cost breakdown --mock` is proven in `tests/commands/test_tf_cost.py`.
    """
    monkeypatch.chdir(tmp_path)
    mcp_dispatcher.answer('{"total_monthly_cost": 108.0}')

    out = tf_cost_breakdown(directory=".", mock=True)

    assert ("total_monthly_cost" in out, mcp_dispatcher.last.sub_args) == (
        True,
        ("tf", "cost", "breakdown", str(tmp_path), "--mock", "--format", "json"),
    )
