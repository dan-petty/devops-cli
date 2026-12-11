"""Unit tests for #5908: pr close/ready passthrough, pr update-branch, no REST fallbacks."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from devops_cli.commands.pr import app
from tests.support.fakes.process import ProcessAnswer
from tests.support.gh_process import answer_gh, answer_origin, fresh_quota, gh_argv, mentions

if TYPE_CHECKING:
    from tests.support.fakes.clock import ClockFake
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.process import ProcessFake

REPO = "example/roadmap"


def _ready_env(process_fake: ProcessFake) -> None:
    fresh_quota()
    answer_origin(process_fake, REPO)


def test_pr_close_forwards_undeclared_arguments_in_order(
    process_fake: ProcessFake,
    clock: ClockFake,
) -> None:
    """`devops pr close 42 --reason foo` forwards `--reason foo` unchanged and returns gh exit."""
    _ready_env(process_fake)
    answer_gh(process_fake, "pr", "close", returncode=0)

    res = CliRunner().invoke(app, ["close", "42", "--reason", "foo"])

    assert res.exit_code == 0
    close_calls = [argv for argv in gh_argv(process_fake) if argv[:2] == ["pr", "close"]]
    assert close_calls == [["pr", "close", "42", "--reason", "foo"]]


def test_pr_close_dry_run_shows_forwarded_arguments_without_calling_gh(
    process_fake: ProcessFake,
) -> None:
    """`devops pr close 42 --reason foo --dry-run` plans the forwarded args with no gh call."""
    _ready_env(process_fake)

    res = CliRunner().invoke(app, ["close", "42", "--reason", "foo", "--dry-run"])

    assert res.exit_code == 0
    assert "gh pr close 42 --reason foo" in res.output
    assert gh_argv(process_fake) == []


def test_pr_ready_undo_uses_mark_draft_and_skips_readiness_verdict(
    process_fake: ProcessFake,
    clock: ClockFake,
) -> None:
    """`devops pr ready 42 --undo` calls `gh pr ready 42 --undo` via `mark_draft` without
    asking `draft_readiness`."""
    _ready_env(process_fake)
    answer_gh(process_fake, "pr", "ready", returncode=0)

    res = CliRunner().invoke(app, ["ready", "42", "--undo"])

    assert res.exit_code == 0
    ready_calls = [argv for argv in gh_argv(process_fake) if argv[:2] == ["pr", "ready"]]
    assert ready_calls == [["pr", "ready", "42", "--repo", REPO, "--undo"]]
    assert not any("checks" in argv for argv in gh_argv(process_fake))


@pytest.mark.parametrize("flag", ["-m", "--monitor", "-f", "--force"])
def test_pr_ready_refuses_non_gh_flags_with_exit_2_before_any_gh_call(
    process_fake: ProcessFake,
    flag: str,
) -> None:
    """`devops pr ready` exits 2 for `-m`, `--monitor`, `-f`, and `--force` with no gh call."""
    _ready_env(process_fake)

    res = CliRunner().invoke(app, ["ready", "42", flag])

    assert res.exit_code == 2
    assert gh_argv(process_fake) == []


def test_pr_ready_refusal_prints_no_force_hint(process_fake: ProcessFake) -> None:
    """`devops pr ready` refusal on a failed check exits 1 and never advises `--force`."""
    _ready_env(process_fake)
    pr_payload = json.dumps(
        {
            "number": 42,
            "state": "open",
            "draft": True,
            "title": "feat(pr): sample",
            "body": "Sample body.",
            "mergeable": True,
            "mergeable_state": "clean",
            "head": {"ref": "feat/sample", "sha": "a" * 40},
            "base": {"ref": "main"},
        }
    )
    answer_gh(process_fake, mentions("pulls/42"), ProcessAnswer(returncode=0, stdout=pr_payload))
    answer_gh(
        process_fake,
        mentions("pr", "checks"),
        ProcessAnswer(
            returncode=1,
            stdout=json.dumps([{"name": "Static Analysis", "bucket": "fail", "state": "FAILURE"}]),
        ),
    )
    answer_gh(
        process_fake,
        mentions("graphql"),
        ProcessAnswer(
            returncode=0,
            stdout=json.dumps(
                {
                    "data": {
                        "repository": {
                            "pullRequest": {
                                "reviewThreads": {
                                    "nodes": [],
                                    "pageInfo": {"hasNextPage": False},
                                },
                                "closingIssuesReferences": {"totalCount": 0, "nodes": []},
                            }
                        }
                    }
                }
            ),
        ),
    )

    res = CliRunner().invoke(app, ["ready", "42"])

    assert res.exit_code == 1
    assert "--force" not in res.output


def test_pr_update_is_unknown_and_update_branch_rejects_all() -> None:
    """`devops pr update` exits 2 (unknown command); `devops pr update-branch --all` exits 2."""
    runner = CliRunner()
    assert runner.invoke(app, ["update", "42"]).exit_code == 2
    assert runner.invoke(app, ["update-branch", "42", "--all"]).exit_code == 2


def test_pr_create_and_edit_make_no_rest_fallback_when_gh_fails(
    process_fake: ProcessFake,
    github_api: GitHubApiFake,
    clock: ClockFake,
) -> None:
    """`devops pr create` and `devops pr edit` return gh's exit code and make no REST fallback."""
    _ready_env(process_fake)
    answer_gh(process_fake, "pr", "create", returncode=1, stderr="gh failed")
    answer_gh(process_fake, "pr", "edit", returncode=1, stderr="gh failed")

    create_res = CliRunner().invoke(app, ["create", "--title", "feat(pr): demo", "--body", "hi"])
    edit_res = CliRunner().invoke(app, ["edit", "42", "--title", "feat(pr): new"])

    assert create_res.exit_code == 1
    assert edit_res.exit_code == 1
    assert github_api.sent == []
    assert not any("api" in argv for argv in gh_argv(process_fake))


def test_pr_ready_undo_dry_run_and_failure_exit_1(
    process_fake: ProcessFake,
    clock: ClockFake,
) -> None:
    """`devops pr ready 42 --undo --dry-run` plans without GET; failing `gh pr ready --undo`
    prints the error and exits 1."""
    _ready_env(process_fake)

    dry = CliRunner().invoke(app, ["ready", "42", "--undo", "--dry-run"])
    assert dry.exit_code == 0
    assert "--undo" in dry.output
    assert gh_argv(process_fake) == []

    answer_gh(process_fake, "pr", "ready", returncode=1, stderr="GraphQL error")
    failed = CliRunner().invoke(app, ["ready", "42", "--undo"])
    assert failed.exit_code == 1
    assert "GraphQL error" in failed.output
