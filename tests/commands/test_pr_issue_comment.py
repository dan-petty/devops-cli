"""Tests for `devops pr comment`, `devops gh pr comment`, and `devops gh issue comment` (#4855)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from devops_cli.ai.mcp.roles import JOB_ROLES, ROLE_OPS, tools_for_role
from devops_cli.ai.mcp.server import mcp
from devops_cli.config.constants import CONST_MCP_EXPOSURE_TABLE
from tests.support.fakes.mcp_dispatcher import DispatcherFake
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.gh_process import gh_argv
from tests.support.mcp_client import call_tool, published_schemas

CliRunnerFn = Callable[..., Any]

_COMMENT_PATHS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("pr", "comment"), "pr", "https://github.com/octo/repo/pull/1#issuecomment-2"),
    (("gh", "pr", "comment"), "pr", "https://github.com/octo/repo/pull/1#issuecomment-2"),
    (("gh", "issue", "comment"), "issue", "https://github.com/octo/repo/issues/1#issuecomment-3"),
)


@pytest.mark.parametrize(("cmd_path", "_group", "_url"), _COMMENT_PATHS)
def test_help_lists_gh_names_and_flags(
    cli: CliRunnerFn,
    cmd_path: tuple[str, ...],
    _group: str,
    _url: str,
) -> None:
    res = cli(*cmd_path, "--help")
    assert res.exit_code == 0
    for token in ("--body", "-b", "--body-file", "-F", "--repo", "-R", "--dry-run"):
        assert token in res.output


@pytest.mark.parametrize(("cmd_path", "_group", "_url"), _COMMENT_PATHS)
@pytest.mark.parametrize(
    "extra_args",
    [
        ("1", "--body", "text", "--body-file", "c.md"),
        ("1",),
    ],
)
def test_conflicting_or_missing_body_source_exits_2(
    cli: CliRunnerFn,
    process_fake: ProcessFake,
    cmd_path: tuple[str, ...],
    _group: str,
    _url: str,
    extra_args: tuple[str, ...],
) -> None:
    res = cli(*cmd_path, *extra_args)
    assert res.exit_code == 2
    assert "--body" in res.output
    assert "--body-file" in res.output
    assert [call.argv for call in process_fake.calls if call.argv[:1] == ["gh"]] == []


@pytest.mark.parametrize(("cmd_path", "gh_group", "_url"), _COMMENT_PATHS)
def test_dry_run_passes_body_file_path_unchanged_without_reading_or_running_gh(
    cli: CliRunnerFn,
    process_fake: ProcessFake,
    tmp_path: Any,
    monkeypatch: pytest.MonkeyPatch,
    cmd_path: tuple[str, ...],
    gh_group: str,
    _url: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    res = cli(*cmd_path, "1", "--body-file", "missing.md", "-R", "octo/repo", "--dry-run")

    assert res.exit_code == 0
    assert "POST repos/octo/repo/issues/1/comments" in res.output
    assert f"gh {gh_group} comment 1 --body-file missing.md --repo octo/repo" in res.output
    assert [call.argv for call in process_fake.calls if call.argv[:1] == ["gh"]] == []


@pytest.mark.parametrize(("cmd_path", "gh_group", "expected_url"), _COMMENT_PATHS)
def test_comment_runs_gh_once_and_prints_returned_url(
    cli: CliRunnerFn,
    gh_edge: ProcessFake,
    cmd_path: tuple[str, ...],
    gh_group: str,
    expected_url: str,
) -> None:
    gh_edge.answer(
        f"gh {gh_group} comment", ProcessAnswer(returncode=0, stdout=expected_url + "\n")
    )

    res = cli(*cmd_path, "1", "--body", "text", "-R", "octo/repo")

    assert res.exit_code == 0
    assert expected_url in res.output
    assert gh_argv(gh_edge) == [[gh_group, "comment", "1", "--body", "text", "--repo", "octo/repo"]]


@pytest.mark.parametrize(("cmd_path", "gh_group", "_url"), _COMMENT_PATHS)
def test_rate_limit_refusal_does_not_retry_comment_post(
    cli: CliRunnerFn,
    gh_edge: ProcessFake,
    cmd_path: tuple[str, ...],
    gh_group: str,
    _url: str,
) -> None:
    gh_edge.answer(
        f"gh {gh_group} comment",
        ProcessAnswer(
            returncode=1,
            stderr="gh: You have exceeded a secondary rate limit (HTTP 403)\n",
        ),
    )

    res = cli(*cmd_path, "1", "--body", "text", "-R", "octo/repo")

    assert res.exit_code != 0
    assert len(gh_argv(gh_edge)) == 1


async def test_mcp_comment_tools_are_text_only_and_ops_only(mcp_dispatcher: DispatcherFake) -> None:
    exposure = {row[0]: row for row in CONST_MCP_EXPOSURE_TABLE}
    assert exposure[("pr", "comment")][2] is False
    assert exposure[("gh", "issue", "comment")][2] is False

    schemas = await published_schemas()
    for tool_name in ("pr_comment", "gh_issue_comment"):
        schema = schemas[tool_name]
        assert set(schema["properties"]) == {"number", "body", "repo", "dry_run"}
        assert "body_file" not in schema["properties"]
        assert set(schema.get("required", [])) == {"number", "body"}

        failed, reply = await call_tool(tool_name, {"number": 1, "body": "ok", "body_file": "c.md"})
        assert (failed, "HALLUCINATED_PARAM" in reply, mcp_dispatcher.calls) == (True, True, [])

    catalogue = await mcp._list_tools()
    ops_names = {tool.name for tool in tools_for_role(ROLE_OPS, catalogue)}
    assert {"pr_comment", "gh_issue_comment"} <= ops_names
    for role in JOB_ROLES:
        role_names = {tool.name for tool in tools_for_role(role, catalogue)}
        assert "pr_comment" not in role_names
        assert "gh_issue_comment" not in role_names
