"""Tests for policy-guarded `devops pr merge` and `devops gh pr merge` (#9564)."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

import pytest

from devops_cli.github.rate_limiter import get_github_rate_limiter
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessAnswer, ProcessFake


@pytest.fixture(autouse=True)
def _seed_gh_quotas() -> None:
    limiter = get_github_rate_limiter()
    reset = time.time() + 3600.0
    for resource in ("core", "graphql"):
        limiter.update_quota(resource, remaining=5000, limit=5000, reset_epoch=reset)


CliRunnerFn = Callable[..., Any]

_HOMELAB = "dan-petty/homelab"
_DEVOPS = "dan-petty/devops-cli"
_HEAD = "a" * 40
_OTHER_HEAD = "b" * 40
_COMMIT_TIME = "2026-12-14T10:00:00Z"
_REVIEW_AFTER = "2026-12-14T10:05:00Z"
_REVIEW_BEFORE = "2026-12-14T09:55:00Z"


def _pull_payload(
    *,
    repo: str = _HOMELAB,
    number: int = 1,
    head_sha: str = _HEAD,
    body: str = "Closes #10",
) -> dict[str, Any]:
    return {
        "number": number,
        "title": "feat(k8s): update config",
        "body": body,
        "state": "open",
        "draft": False,
        "merged": False,
        "html_url": f"https://github.com/{repo}/pull/{number}",
        "head": {"sha": head_sha, "ref": "feat/10-update"},
        "base": {"sha": "0" * 40, "ref": "main"},
        "user": {"login": "octocat"},
        "labels": [],
    }


def _commit_payload(sha: str = _HEAD, date: str = _COMMIT_TIME) -> dict[str, Any]:
    return {
        "sha": sha,
        "commit": {
            "committer": {"date": date},
            "author": {"date": date},
        },
    }


def _comment_payload(
    *,
    repo: str = _HOMELAB,
    item: int = 1,
    comment_id: int = 500,
    body: str = f"Reviewed head {_HEAD}. Open person steps: 0.",
    created_at: str = _REVIEW_AFTER,
) -> dict[str, Any]:
    return {
        "id": comment_id,
        "body": body,
        "created_at": created_at,
        "updated_at": created_at,
        "issue_url": f"https://api.github.com/repos/{repo}/issues/{item}",
        "html_url": f"https://github.com/{repo}/pull/{item}#issuecomment-{comment_id}",
    }


def _checks_pass() -> ProcessAnswer:
    return ProcessAnswer(
        stdout=json.dumps(
            [
                {
                    "name": "CI gate",
                    "state": "SUCCESS",
                    "bucket": "pass",
                    "workflow": "CI",
                    "link": "",
                }
            ]
        )
    )


def _checks_fail() -> ProcessAnswer:
    return ProcessAnswer(
        stdout=json.dumps(
            [
                {
                    "name": "CI gate",
                    "state": "FAILURE",
                    "bucket": "fail",
                    "workflow": "CI",
                    "link": "",
                },
                {
                    "name": "Semantic PR title",
                    "state": "SUCCESS",
                    "bucket": "pass",
                    "workflow": "CI",
                    "link": "",
                },
            ]
        )
    )


def _route_valid_merge_reads(
    github_api: GitHubApiFake,
    *,
    repo: str = _HOMELAB,
    number: int = 1,
    head_sha: str = _HEAD,
    comment_item: int = 1,
    comment_id: int = 500,
    comment_body: str | None = None,
    comment_time: str = _REVIEW_AFTER,
    pr_body: str = "Closes #10",
) -> str:
    github_api.route(
        "GET",
        f"/repos/{repo}/pulls/{number}",
        github_json(_pull_payload(repo=repo, number=number, head_sha=head_sha, body=pr_body)),
    )
    github_api.route(
        "GET",
        f"/repos/{repo}/commits/{head_sha}",
        github_json(_commit_payload(sha=head_sha)),
    )
    body = comment_body if comment_body is not None else f"Second-agent review for {head_sha}."
    github_api.route(
        "GET",
        f"/repos/{repo}/issues/comments/{comment_id}",
        github_json(
            _comment_payload(
                repo=repo,
                item=comment_item,
                comment_id=comment_id,
                body=body,
                created_at=comment_time,
            )
        ),
    )
    segment = "pull" if comment_item == number else "issues"
    return f"https://github.com/{repo}/{segment}/{comment_item}#issuecomment-{comment_id}"


def _gh_calls(process_fake: ProcessFake) -> list[list[str]]:
    return [list(call.argv) for call in process_fake.calls if call.argv and call.argv[0] == "gh"]


@pytest.mark.parametrize("argv", [("pr", "merge", "--help"), ("gh", "pr", "merge", "--help")])
def test_pr_merge_help_lists_options(cli: CliRunnerFn, argv: tuple[str, ...]) -> None:
    """`devops pr merge --help` and `devops gh pr merge --help` list all merge options."""
    result = cli(*argv)

    assert result.exit_code == 0
    for opt in ("--match-head-commit", "--review", "--auto", "--dry-run", "--repo"):
        assert opt in result.output


def test_pr_merge_allows_agent_in_configured_repo(
    cli: CliRunnerFn,
    agent_caller: None,
    config: Callable[..., Any],
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """An agent caller in an allowed repo with matching head, valid review, and passing checks merges."""
    del agent_caller
    config(pr={"merge": {"agent_repositories": [_HOMELAB]}})
    review_url = _route_valid_merge_reads(github_api, repo=_HOMELAB, number=1)
    process_fake.answer(
        [
            "gh",
            "pr",
            "checks",
            "1",
            "--json",
            "name,state,bucket,workflow,link",
            "--repo",
            _HOMELAB,
        ],
        _checks_pass(),
    )
    expected_merge = [
        "gh",
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--squash",
        "--match-head-commit",
        _HEAD,
    ]
    process_fake.answer(expected_merge, ProcessAnswer(stdout="Merged pull request #1\n"))

    result = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        review_url,
    )

    assert result.exit_code == 0, result.output
    merge_calls = [c for c in _gh_calls(process_fake) if c[:3] == ["gh", "pr", "merge"]]
    assert merge_calls == [expected_merge]


def test_pr_merge_allows_review_comment_on_closed_issue(
    cli: CliRunnerFn,
    agent_caller: None,
    config: Callable[..., Any],
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """A review comment on an issue closed by the PR is accepted as review evidence."""
    del agent_caller
    config(pr={"merge": {"agent_repositories": [_HOMELAB]}})
    review_url = _route_valid_merge_reads(
        github_api, repo=_HOMELAB, number=1, comment_item=10, pr_body="Closes #10"
    )
    process_fake.answer(
        [
            "gh",
            "pr",
            "checks",
            "1",
            "--json",
            "name,state,bucket,workflow,link",
            "--repo",
            _HOMELAB,
        ],
        _checks_pass(),
    )
    expected_merge = [
        "gh",
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--squash",
        "--match-head-commit",
        _HEAD,
    ]
    process_fake.answer(expected_merge, ProcessAnswer(stdout="Merged pull request #1\n"))

    result = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        review_url,
    )

    assert result.exit_code == 0, result.output
    merge_calls = [c for c in _gh_calls(process_fake) if c[:3] == ["gh", "pr", "merge"]]
    assert merge_calls == [expected_merge]


def test_pr_merge_refuses_agent_outside_policy(
    cli: CliRunnerFn,
    agent_caller: None,
    process_fake: ProcessFake,
) -> None:
    """Default empty policy refuses agent merges on devops-cli with 0 gh calls."""
    del agent_caller
    result = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _DEVOPS,
        "--match-head-commit",
        _HEAD,
        "--review",
        f"https://github.com/{_DEVOPS}/pull/1#issuecomment-500",
    )

    assert result.exit_code != 0
    assert _gh_calls(process_fake) == []
    assert "pr.merge.agent_repositories" in result.output


def test_pr_merge_allows_person_outside_policy_without_review(
    cli: CliRunnerFn,
    person_caller: None,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """A person caller merges outside the agent allowlist without --review when checks pass."""
    del person_caller
    github_api.route(
        "GET",
        f"/repos/{_DEVOPS}/pulls/1",
        github_json(_pull_payload(repo=_DEVOPS, number=1, head_sha=_HEAD)),
    )
    process_fake.answer(
        ["gh", "pr", "checks", "1", "--json", "name,state,bucket,workflow,link", "--repo", _DEVOPS],
        _checks_pass(),
    )
    expected_merge = [
        "gh",
        "pr",
        "merge",
        "1",
        "--repo",
        _DEVOPS,
        "--squash",
        "--match-head-commit",
        _HEAD,
    ]
    process_fake.answer(expected_merge, ProcessAnswer(stdout="Merged pull request #1\n"))

    result = cli("pr", "merge", "1", "--repo", _DEVOPS, "--match-head-commit", _HEAD)

    assert result.exit_code == 0, result.output
    assert "pr.merge.agent_repositories" not in result.output
    merge_calls = [c for c in _gh_calls(process_fake) if c[:3] == ["gh", "pr", "merge"]]
    assert merge_calls == [expected_merge]


def test_pr_merge_requires_match_head_commit(
    cli: CliRunnerFn,
    person_caller: None,
    process_fake: ProcessFake,
) -> None:
    """Missing --match-head-commit exits nonzero with 0 gh calls."""
    del person_caller
    result = cli("pr", "merge", "1", "--repo", _DEVOPS)

    assert result.exit_code != 0
    assert _gh_calls(process_fake) == []
    assert "--match-head-commit" in result.output


def test_pr_merge_refuses_moved_head(
    cli: CliRunnerFn,
    person_caller: None,
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Moved PR head exits nonzero, makes 0 gh calls, and names expected and actual head."""
    del person_caller
    github_api.route(
        "GET",
        f"/repos/{_DEVOPS}/pulls/1",
        github_json(_pull_payload(repo=_DEVOPS, number=1, head_sha=_OTHER_HEAD)),
    )

    result = cli("pr", "merge", "1", "--repo", _DEVOPS, "--match-head-commit", _HEAD)

    assert result.exit_code != 0
    assert _gh_calls(process_fake) == []
    assert _HEAD in result.output
    assert _OTHER_HEAD in result.output


def test_pr_merge_requires_review_for_agent(
    cli: CliRunnerFn,
    agent_caller: None,
    config: Callable[..., Any],
    process_fake: ProcessFake,
) -> None:
    """Agent merge without --review exits nonzero with 0 gh calls and names --review."""
    del agent_caller
    config(pr={"merge": {"agent_repositories": [_HOMELAB]}})

    result = cli("pr", "merge", "1", "--repo", _HOMELAB, "--match-head-commit", _HEAD)

    assert result.exit_code != 0
    assert _gh_calls(process_fake) == []
    assert "--review" in result.output


def test_pr_merge_refuses_foreign_review_comment(
    cli: CliRunnerFn,
    agent_caller: None,
    config: Callable[..., Any],
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """A --review URL on another PR or unrelated issue exits nonzero with 0 gh calls."""
    del agent_caller
    config(pr={"merge": {"agent_repositories": [_HOMELAB]}})
    github_api.route(
        "GET",
        f"/repos/{_HOMELAB}/pulls/1",
        github_json(_pull_payload(repo=_HOMELAB, number=1, head_sha=_HEAD, body="Closes #10")),
    )

    result = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        f"https://github.com/{_HOMELAB}/pull/99#issuecomment-500",
    )

    assert result.exit_code != 0
    assert _gh_calls(process_fake) == []
    assert "#1" in result.output


def test_pr_merge_refuses_stale_review_comment(
    cli: CliRunnerFn,
    agent_caller: None,
    config: Callable[..., Any],
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """A review comment older than the head commit exits nonzero with 0 gh calls."""
    del agent_caller
    config(pr={"merge": {"agent_repositories": [_HOMELAB]}})
    review_url = _route_valid_merge_reads(
        github_api, repo=_HOMELAB, number=1, comment_time=_REVIEW_BEFORE
    )

    result = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        review_url,
    )

    assert result.exit_code != 0
    assert _gh_calls(process_fake) == []
    assert _HEAD in result.output


def test_pr_merge_refuses_review_comment_missing_head_sha(
    cli: CliRunnerFn,
    agent_caller: None,
    config: Callable[..., Any],
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """A review comment lacking the full head SHA exits nonzero with 0 gh calls."""
    del agent_caller
    config(pr={"merge": {"agent_repositories": [_HOMELAB]}})
    review_url = _route_valid_merge_reads(
        github_api, repo=_HOMELAB, number=1, comment_body="Looks good to me!"
    )

    result = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        review_url,
    )

    assert result.exit_code != 0
    assert _gh_calls(process_fake) == []
    assert _HEAD in result.output


def test_pr_merge_refuses_failed_checks_without_auto(
    cli: CliRunnerFn,
    agent_caller: None,
    config: Callable[..., Any],
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Failed checks without --auto exit nonzero, make 0 gh pr merge calls, and name the failed check."""
    del agent_caller
    config(pr={"merge": {"agent_repositories": [_HOMELAB]}})
    review_url = _route_valid_merge_reads(github_api, repo=_HOMELAB, number=1)
    process_fake.answer(
        [
            "gh",
            "pr",
            "checks",
            "1",
            "--json",
            "name,state,bucket,workflow,link",
            "--repo",
            _HOMELAB,
        ],
        _checks_fail(),
    )

    result = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        review_url,
    )

    assert result.exit_code != 0
    merge_calls = [c for c in _gh_calls(process_fake) if c[:3] == ["gh", "pr", "merge"]]
    assert merge_calls == []
    assert "CI gate" in result.output


def test_pr_merge_auto_passes_auto_flag(
    cli: CliRunnerFn,
    agent_caller: None,
    config: Callable[..., Any],
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """With --auto, gh pr merge receives --auto once policy, head, and review guards pass."""
    del agent_caller
    config(pr={"merge": {"agent_repositories": [_HOMELAB]}})
    review_url = _route_valid_merge_reads(github_api, repo=_HOMELAB, number=1)
    expected_merge = [
        "gh",
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--squash",
        "--match-head-commit",
        _HEAD,
        "--auto",
    ]
    process_fake.answer(expected_merge, ProcessAnswer(stdout="Auto-merge enabled\n"))

    result = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        review_url,
        "--auto",
    )

    assert result.exit_code == 0, result.output
    assert _gh_calls(process_fake) == [expected_merge]


def test_pr_merge_dry_run_sends_no_write_and_prints_plan(
    cli: CliRunnerFn,
    agent_caller: None,
    config: Callable[..., Any],
    refuse_requests: list[str],
    process_fake: ProcessFake,
) -> None:
    """--dry-run exits 0, makes 0 external requests or gh calls, and prints planned gh pr merge."""
    del agent_caller
    config(pr={"merge": {"agent_repositories": [_HOMELAB]}})

    result = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        f"https://github.com/{_HOMELAB}/pull/1#issuecomment-500",
        "--dry-run",
    )

    assert result.exit_code == 0, result.output
    assert refuse_requests == []
    assert _gh_calls(process_fake) == []
    assert f"gh pr merge 1 --repo {_HOMELAB} --squash --match-head-commit {_HEAD}" in result.output


def test_pr_merge_supports_pr_review_and_discussion_urls_and_rejects_bad_urls(
    cli: CliRunnerFn,
    agent_caller: None,
    config: Callable[..., Any],
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """`--review` supports `#pullrequestreview-` and `#discussion_r` URLs and refuses bad URLs."""
    del agent_caller
    config(pr={"merge": {"agent_repositories": [_HOMELAB]}})

    bad = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        "https://example.com/not-a-review",
        "--dry-run",
    )
    assert bad.exit_code != 0
    assert "Invalid --review" in bad.output

    github_api.route(
        "GET",
        f"/repos/{_HOMELAB}/pulls/1",
        github_json(_pull_payload(repo=_HOMELAB, number=1, head_sha=_HEAD)),
    )
    github_api.route(
        "GET",
        f"/repos/{_HOMELAB}/commits/{_HEAD}",
        github_json(_commit_payload(sha=_HEAD)),
    )
    github_api.route(
        "GET",
        f"/repos/{_HOMELAB}/pulls/1/reviews/77",
        github_json({"id": 77, "body": f"LGTM {_HEAD}", "submitted_at": _REVIEW_AFTER}),
    )
    github_api.route(
        "GET",
        f"/repos/{_HOMELAB}/pulls/comments/88",
        github_json(
            {
                "id": 88,
                "body": f"Checked {_HEAD}",
                "created_at": _REVIEW_AFTER,
                "pull_request_url": f"https://api.github.com/repos/{_HOMELAB}/pulls/99",
            }
        ),
    )
    expected_merge = [
        "gh",
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--squash",
        "--match-head-commit",
        _HEAD,
        "--auto",
    ]
    process_fake.answer(expected_merge, ProcessAnswer(stdout="Auto-merge enabled\n"))

    ok_review = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        f"https://github.com/{_HOMELAB}/pull/1#pullrequestreview-77",
        "--auto",
    )
    assert ok_review.exit_code == 0, ok_review.output

    forged_discussion = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        f"https://github.com/{_HOMELAB}/pull/1#discussion_r88",
        "--auto",
    )
    assert forged_discussion.exit_code != 0
    assert "#1" in forged_discussion.output


def test_pr_merge_handles_forged_issue_comment_unread_checks_gh_error_and_bad_config(
    cli: CliRunnerFn,
    agent_caller: None,
    config: Callable[..., Any],
    github_api: GitHubApiFake,
    process_fake: ProcessFake,
) -> None:
    """Covers forged issue_url, unreadable checks, gh merge exit error, and config validation."""
    del agent_caller
    from pydantic import ValidationError

    from devops_cli.config.settings import PrMergeConfig

    with pytest.raises(ValidationError, match=r"pr\.merge\.agent_repositories"):
        PrMergeConfig(agent_repositories=["not-a-repo"])

    config(pr={"merge": {"agent_repositories": [_HOMELAB]}})
    github_api.route(
        "GET",
        f"/repos/{_HOMELAB}/pulls/1",
        github_json(_pull_payload(repo=_HOMELAB, number=1, head_sha=_HEAD, body="")),
    )
    github_api.route(
        "GET",
        f"/repos/{_HOMELAB}/issues/comments/999",
        github_json(_comment_payload(repo=_HOMELAB, item=42, comment_id=999)),
    )
    forged = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        f"https://github.com/{_HOMELAB}/pull/1#issuecomment-999",
        "--auto",
    )
    assert forged.exit_code != 0
    assert "another item" in forged.output

    review_url = _route_valid_merge_reads(github_api, repo=_HOMELAB, number=1)
    checks_cmd = [
        "gh",
        "pr",
        "checks",
        "1",
        "--json",
        "name,state,bucket,workflow,link",
        "--repo",
        _HOMELAB,
    ]
    process_fake.answer(checks_cmd, ProcessAnswer(returncode=1, stderr="api unavailable"))
    unread = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        review_url,
    )
    assert unread.exit_code != 0
    assert "could not be read" in unread.output

    merge_cmd = [
        "gh",
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--squash",
        "--match-head-commit",
        _HEAD,
        "--auto",
    ]
    process_fake.answer(merge_cmd, ProcessAnswer(returncode=1, stderr="merge blocked by ruleset"))
    gh_err = cli(
        "pr",
        "merge",
        "1",
        "--repo",
        _HOMELAB,
        "--match-head-commit",
        _HEAD,
        "--review",
        review_url,
        "--auto",
    )
    assert gh_err.exit_code == 1
    assert "merge blocked by ruleset" in gh_err.output
