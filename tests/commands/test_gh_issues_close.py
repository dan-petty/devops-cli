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
def test_close_refuses_incomplete_duplicate_comment_file_and_unknown_reason_before_gh(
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


def test_transfer_with_repo_and_dry_run(cli: Callable[..., Any], gh_edge: ProcessFake) -> None:
    dry = cli("gh", "issue", "transfer", "7", "owner/dest", "-R", REPO, "--dry-run")
    assert dry.exit_code == 0
    assert gh_edge.calls == []
    assert "gh issue transfer 7 owner/dest" in " ".join(dry.output.split())

    gh_edge.answer(
        ["gh", "issue", "transfer"],
        ProcessAnswer(stdout="https://github.com/owner/dest/issues/1\n"),
    )
    transfer_res = cli("gh", "issue", "transfer", "7", "owner/dest", "-R", REPO)
    assert transfer_res.exit_code == 0
    assert gh_argv(gh_edge) == [["issue", "transfer", "7", "owner/dest", "--repo", REPO]]


def test_store_already_closed_names_reopen() -> None:
    err = already_closed(7, {})
    assert "devops gh issue reopen 7" in str(err)
    assert "--state open" not in str(err)


def test_close_help_names_duplicate_of_and_duplicate(cli: Callable[..., Any]) -> None:
    result = cli("gh", "issue", "close", "--help")
    assert result.exit_code == 0
    assert "--duplicate-of" in result.stdout
    assert "duplicate" in result.stdout
    assert "--confirm" in result.stdout


def test_close_duplicate_passes_limits_and_forwards_reason_and_target(
    cli: Callable[..., Any], gh_edge: ProcessFake
) -> None:
    import json

    gh_edge.answer(
        ["gh", "api", f"repos/{REPO}/issues/42"],
        ProcessAnswer(
            stdout=json.dumps(
                {"number": 42, "state": "open", "sub_issues_summary": {"total": 0, "completed": 0}}
            )
        ),
    )
    gh_edge.answer(
        ["gh", "api", f"repos/{REPO}/pulls?state=open&per_page=100"],
        ProcessAnswer(stdout="[]"),
    )
    gh_edge.answer(
        ["gh", "api", f"repos/{REPO}/issues/41"],
        ProcessAnswer(stdout=json.dumps({"number": 41, "state": "open"})),
    )
    gh_edge.answer(["gh", "issue", "close"], ProcessAnswer(stdout="Closed #42\n"))

    result = cli(
        "gh",
        "issue",
        "close",
        "42",
        "--reason",
        "duplicate",
        "--duplicate-of",
        "41",
        "--confirm",
        "-R",
        REPO,
    )
    assert result.exit_code == 0, result.output
    close_calls = [argv for argv in gh_argv(gh_edge) if argv[:2] == ["issue", "close"]]
    assert len(close_calls) == 1
    assert " ".join(close_calls[0]).startswith("issue close 42 --reason duplicate")
    assert "#41" in " ".join(close_calls[0])


def test_close_duplicate_refuses_same_issue_other_repo_open_child_and_open_pull(
    cli: Callable[..., Any], gh_edge: ProcessFake
) -> None:
    import json

    same = cli(
        "gh",
        "issue",
        "close",
        "42",
        "--reason",
        "duplicate",
        "--duplicate-of",
        "42",
        "--confirm",
        "-R",
        REPO,
    )
    assert same.exit_code == 1
    assert gh_edge.calls == []

    other_repo = cli(
        "gh",
        "issue",
        "close",
        "42",
        "--reason",
        "duplicate",
        "--duplicate-of",
        "other/repo#41",
        "--confirm",
        "-R",
        REPO,
    )
    assert other_repo.exit_code == 1
    assert gh_edge.calls == []

    gh_edge.answer(
        ["gh", "api", f"repos/{REPO}/issues/42"],
        ProcessAnswer(
            stdout=json.dumps(
                {"number": 42, "state": "open", "sub_issues_summary": {"total": 1, "completed": 0}}
            )
        ),
    )
    with_child = cli(
        "gh",
        "issue",
        "close",
        "42",
        "--reason",
        "duplicate",
        "--duplicate-of",
        "41",
        "--confirm",
        "-R",
        REPO,
    )
    assert with_child.exit_code == 1
    assert not any(argv[:2] == ["issue", "close"] for argv in gh_argv(gh_edge))

    gh_edge.calls.clear()
    gh_edge.answer(
        ["gh", "api", f"repos/{REPO}/issues/42"],
        ProcessAnswer(
            stdout=json.dumps(
                {"number": 42, "state": "open", "sub_issues_summary": {"total": 0, "completed": 0}}
            )
        ),
    )
    gh_edge.answer(
        ["gh", "api", f"repos/{REPO}/pulls?state=open&per_page=100"],
        ProcessAnswer(stdout=json.dumps([{"number": 99, "head": {"ref": "feat/42-work"}}])),
    )
    with_pull = cli(
        "gh",
        "issue",
        "close",
        "42",
        "--reason",
        "duplicate",
        "--duplicate-of",
        "41",
        "--confirm",
        "-R",
        REPO,
    )
    assert with_pull.exit_code == 1
    assert not any(argv[:2] == ["issue", "close"] for argv in gh_argv(gh_edge))


def test_close_duplicate_checks_confirm_target_reason_comment_and_intake_run(
    cli: Callable[..., Any], gh_edge: ProcessFake
) -> None:
    import json

    from devops_cli.core.passthrough import record_intake_flagged_issue

    unconfirmed = cli(
        "gh", "issue", "close", "42", "--reason", "duplicate", "--duplicate-of", "41", "-R", REPO
    )
    assert unconfirmed.exit_code == 0
    assert "Plan only" in unconfirmed.output
    assert gh_edge.calls == []

    missing_ref = cli(
        "gh",
        "issue",
        "close",
        "42",
        "--reason",
        "duplicate",
        "--duplicate-of",
        "41",
        "-c",
        "Closing without link.",
        "--confirm",
        "-R",
        REPO,
    )
    assert missing_ref.exit_code == 1
    assert gh_edge.calls == []

    gh_edge.answer(
        ["gh", "api", f"repos/{REPO}/issues/42"],
        ProcessAnswer(
            stdout=json.dumps(
                {"number": 42, "state": "open", "sub_issues_summary": {"total": 0, "completed": 0}}
            )
        ),
    )
    gh_edge.answer(
        ["gh", "api", f"repos/{REPO}/pulls?state=open&per_page=100"],
        ProcessAnswer(stdout="[]"),
    )
    gh_edge.answer(
        ["gh", "api", f"repos/{REPO}/issues/41"],
        ProcessAnswer(
            stdout=json.dumps({"number": 41, "state": "closed", "state_reason": "not planned"})
        ),
    )
    bad_target = cli(
        "gh",
        "issue",
        "close",
        "42",
        "--reason",
        "duplicate",
        "--duplicate-of",
        "41",
        "--confirm",
        "-R",
        REPO,
    )
    assert bad_target.exit_code == 1
    assert not any(argv[:2] == ["issue", "close"] for argv in gh_argv(gh_edge))

    gh_edge.calls.clear()
    record_intake_flagged_issue(42)
    same_intake_run = cli(
        "gh",
        "issue",
        "close",
        "42",
        "--reason",
        "duplicate",
        "--duplicate-of",
        "41",
        "--confirm",
        "-R",
        REPO,
    )
    assert same_intake_run.exit_code == 1
    assert gh_edge.calls == []

    from devops_cli.core.passthrough import intake_run_context, require_duplicate_close_slot
    from devops_cli.exceptions.validation import ValidationError

    with intake_run_context():
        with pytest.raises(ValidationError, match="intake run"):
            require_duplicate_close_slot(99)

    bad_format = cli(
        "gh",
        "issue",
        "close",
        "42",
        "--reason",
        "duplicate",
        "--duplicate-of",
        "not-an-issue",
        "--confirm",
        "-R",
        REPO,
    )
    assert bad_format.exit_code == 1

    gh_edge.calls.clear()
    gh_edge.answer(
        ["gh", "api", f"repos/{REPO}/issues/42"],
        ProcessAnswer(returncode=1, stderr="API error"),
    )
    api_err = cli(
        "gh",
        "issue",
        "close",
        "42",
        "--reason",
        "duplicate",
        "--duplicate-of",
        f"{REPO}#41",
        "--confirm",
        "-R",
        REPO,
    )
    assert api_err.exit_code == 1
