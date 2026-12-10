"""The MCP mirror of `devops roadmap intake`: it plans by default and builds a command line that
the CLI accepts (#1335).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.mcp import server as mcp_server
from tests.support.fakes.mcp_dispatcher import DispatcherFake
from tests.support.mcp_client import registered_tool
from tests.support.roadmap_intake import REPO, FakeModel, Roadmap

# ── Agent candidates (#1959) ──────────────────────────────────────────────────


PARENT = "https://github.com/example/roadmap/issues/1"


def test_the_mcp_mirror_plans_by_default_and_builds_a_command_line_the_cli_accepts(
    opened: Roadmap,
    fake_model: FakeModel,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mcp_dispatcher: DispatcherFake,
) -> None:
    """The tool plans by default and hands the dispatcher a command line that the CLI accepts."""
    opened.issue("feat: from mcp")
    monkeypatch.chdir(tmp_path)
    tool = asyncio.run(registered_tool("roadmap_intake"))
    names = {listed.name for listed in asyncio.run(mcp_server.mcp._list_tools())}
    temp_body = tmp_path / "body.txt"
    temp_body.write_text("text", encoding="utf-8")
    mcp_dispatcher.answer("proposal call(s): 1")

    planned = mcp_server.roadmap_intake(repo=REPO)
    mcp_server.roadmap_intake(repo=REPO, issue=[1])
    mcp_server.roadmap_intake(
        repo=REPO,
        title="feat: via mcp",
        body_file=temp_body,
        source=PARENT,
    )
    mcp_server.roadmap_intake(repo=REPO, confirm=True)

    properties = tool.parameters["properties"] if tool else {}
    assert (
        "roadmap_intake" in names,
        "confirm" in properties,
        "proposal call(s)" in planned,
        [call.sub_args for call in mcp_dispatcher.calls],
    ) == (
        True,
        True,
        True,
        [
            ("roadmap", "intake", "--repo", REPO, "--filed-by", "agent"),
            ("roadmap", "intake", "--repo", REPO, "--issue", "1", "--filed-by", "agent"),
            (
                "roadmap",
                "intake",
                "--repo",
                REPO,
                "--title",
                "feat: via mcp",
                "--body-file",
                str(temp_body),
                "--source",
                PARENT,
                "--filed-by",
                "agent",
            ),
            ("roadmap", "intake", "--repo", REPO, "--filed-by", "agent", "--confirm"),
        ],
    )


def test_the_command_line_of_the_mirror_previews_with_no_write_and_confirms_with_one(
    opened: Roadmap,
    fake_model: FakeModel,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mcp_dispatcher: DispatcherFake,
    cli: Callable[..., Any],
) -> None:
    """A preview writes nothing to the store, the `--confirm` line writes to it, and the body file
    exists while its command runs."""
    opened.issue("feat: from mcp")
    monkeypatch.chdir(tmp_path)
    temp_body = tmp_path / "body.txt"
    temp_body.write_text("text", encoding="utf-8")
    mcp_dispatcher.answer("")
    before = len(opened.store.job_writes())

    mcp_server.roadmap_intake(repo=REPO)
    mcp_server.roadmap_intake(repo=REPO, issue=[1])
    mcp_server.roadmap_intake(repo=REPO, title="feat: via mcp", body_file=temp_body, source=PARENT)
    previewed = len(opened.store.job_writes())
    mcp_server.roadmap_intake(repo=REPO, confirm=True)

    results = [cli(*call.sub_args) for call in mcp_dispatcher.calls]

    assert (
        [result.exit_code for result in results],
        "proposal call(s)" in results[0].output,
        previewed - before,
        len(opened.store.job_writes()) > previewed,
        temp_body.exists(),
    ) == ([0, 0, 0, 0], True, 0, True, True)


def test_the_mcp_mirror_dry_run_makes_no_request(
    no_requests: None, mcp_dispatcher: DispatcherFake
) -> None:
    """The tool hands `--dry-run` to the command, and the command makes no request."""
    mcp_dispatcher.answer("Dry run: no request was made")

    output = mcp_server.roadmap_intake(repo=REPO, dry_run=True, issue=[3])

    assert ("Dry run: no request was made" in output, mcp_dispatcher.last.sub_args) == (
        True,
        ("roadmap", "intake", "--repo", REPO, "--issue", "3", "--filed-by", "agent", "--dry-run"),
    )
