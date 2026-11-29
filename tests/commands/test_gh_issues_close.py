"""`devops gh issue close` and `reopen` pass through to `gh` once with duplicate refusal (#5226)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from devops_cli.roadmap.stores.store import already_closed
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.gh_process import gh_argv

REPO = "example/repo"


def test_close_with_reason_and_comment_runs_gh_once_without_rest(
    cli: Callable[..., Any], gh_edge: ProcessFake
) -> None:
    gh_edge.answer(["gh", "issue", "close"], ProcessAnswer(stdout="Closed #7\n"))
    result = cli(
        "gh", "issue", "close", "7", "-r", "not planned", "-c", "Superseded by #8.", "-R", REPO
    )
    assert result.exit_code == 0
    assert gh_argv(gh_edge) == [
        [
            "issue",
            "close",
            "7",
            "-r",
            "not planned",
            "-c",
            "Superseded by #8.",
            "--repo",
            REPO,
        ]
    ]


def test_close_defaults_to_completed(cli: Callable[..., Any], gh_edge: ProcessFake) -> None:
    gh_edge.answer(["gh", "issue", "close"], ProcessAnswer(stdout="Closed #7\n"))
    result = cli("gh", "issue", "close", "7")
    assert result.exit_code == 0
    assert gh_argv(gh_edge) == [["issue", "close", "7", "-r", "completed"]]


@pytest.mark.parametrize(
    "bad_args",
    [
        ("-r", "duplicate"),
        ("-rduplicate",),
        ("--reason=duplicate",),
        ("--duplicate-of", "8"),
        ("--comment-file", "body.md"),
        ("--reason", "wontfix"),
    ],
)
def test_close_refuses_duplicate_comment_file_and_unknown_reason_before_gh(
    cli: Callable[..., Any], gh_edge: ProcessFake, bad_args: tuple[str, ...]
) -> None:
    result = cli("gh", "issue", "close", "7", *bad_args, "-R", REPO)
    assert result.exit_code == 2
    assert gh_edge.calls == []


def test_close_rate_limit_or_pr_refusal_runs_gh_once_and_forwards_stderr(
    cli: Callable[..., Any], gh_edge: ProcessFake
) -> None:
    gh_edge.answer(
        ["gh", "issue", "close"],
        ProcessAnswer(
            returncode=1,
            stdout="Posted comment.\n",
            stderr="API rate limit exceeded; retry after 2026-11-29T04:00:00Z\n",
        ),
    )
    rate_res = cli("gh", "issue", "close", "7", "-c", "Done in #9.")
    assert rate_res.exit_code == 1
    assert "retry after 2026-11-29T04:00:00Z" in rate_res.output
    assert len(gh_edge.calls) == 1

    gh_edge.calls.clear()
    gh_edge.answer(
        ["gh", "issue", "close"],
        ProcessAnswer(returncode=1, stderr="#8 is a pull request, not an issue\n"),
    )
    pr_res = cli("gh", "issue", "close", "8")
    assert pr_res.exit_code == 1
    assert "pull request" in pr_res.output
    assert len(gh_edge.calls) == 1


def test_close_already_closed_forwards_warning_and_exit_zero(
    cli: Callable[..., Any], gh_edge: ProcessFake
) -> None:
    gh_edge.answer(
        ["gh", "issue", "close"],
        ProcessAnswer(returncode=0, stderr="! Issue example/repo#7 is already closed\n"),
    )
    result = cli("gh", "issue", "close", "7", "-r", "completed", "-R", REPO)
    assert result.exit_code == 0
    assert "already closed" in result.output
    assert len(gh_edge.calls) == 1


def test_reopen_with_comment_and_dry_run(cli: Callable[..., Any], gh_edge: ProcessFake) -> None:
    dry = cli("gh", "issue", "close", "7", "-r", "not planned", "-c", "Evidence.", "--dry-run")
    assert dry.exit_code == 0
    assert gh_edge.calls == []
    assert "gh issue close 7" in " ".join(dry.output.split())

    gh_edge.answer(["gh", "issue", "reopen"], ProcessAnswer(stdout="Reopened #7\n"))
    reopen_res = cli("gh", "issue", "reopen", "7", "-c", "Reopening.", "-R", REPO)
    assert reopen_res.exit_code == 0
    assert gh_argv(gh_edge) == [["issue", "reopen", "7", "-c", "Reopening.", "--repo", REPO]]


def test_store_already_closed_names_reopen() -> None:
    err = already_closed(7, {})
    assert "devops gh issue reopen 7" in str(err)
    assert "--state open" not in str(err)
