"""Unit tests for the typed webhook payloads."""

from __future__ import annotations

from datetime import UTC, datetime

from devops_cli.models.webhooks import GitHubWebhookPayload


def test_a_pull_request_payload_validates() -> None:
    """A pull request payload gives the number of its pull request and no issue."""
    pull_request = GitHubWebhookPayload.model_validate(
        {
            "action": "synchronize",
            "repository": {"full_name": "example/example"},
            "pull_request": {"number": 42},
        },
    )

    assert pull_request.pull_request is not None
    assert pull_request.pull_request.number == 42
    assert pull_request.issue is None


def test_an_issue_comment_payload_exposes_the_comment_and_the_pull_request_marker() -> None:
    """Verify that a comment payload carries its comment and the marker of a pull request issue."""
    comment = GitHubWebhookPayload.model_validate(
        {
            "action": "created",
            "repository": {"full_name": "example/example"},
            "issue": {
                "number": 7,
                "pull_request": {"url": "https://api.example.com/repos/example/example/pulls/42"},
            },
            "comment": {
                "body": "implement: retry",
                "author_association": "MEMBER",
                "created_at": "2026-11-23T22:18:00Z",
            },
            "sender": {"login": "example-person"},
        },
    )
    issue = GitHubWebhookPayload.model_validate(
        {
            "action": "opened",
            "repository": {"full_name": "example/example"},
            "issue": {"number": 7},
        },
    )

    assert comment.comment is not None
    assert comment.comment.body == "implement: retry"
    assert comment.comment.author_association == "MEMBER"
    assert comment.comment.created_at == datetime(2026, 11, 23, 22, 18, tzinfo=UTC)
    assert comment.issue is not None
    assert comment.issue.pull_request is not None
    assert comment.issue.pull_request.number is None

    assert issue.comment is None
    assert issue.issue is not None
    assert issue.issue.pull_request is None


def test_a_published_release_payload_parses() -> None:
    """Verify that a published release payload exposes its tag, its URL, its body and its flags."""
    payload = GitHubWebhookPayload.model_validate(
        {
            "action": "published",
            "repository": {"full_name": "example/example"},
            "release": {
                "tag_name": "v1.2.3",
                "html_url": "https://github.com/example/example/releases/tag/v1.2.3",
                "body": "## What changed\n\n- Close #123",
                "draft": False,
                "prerelease": False,
                "published_at": "2026-11-24T05:20:00Z",
            },
        },
    )

    assert payload.action == "published"
    assert payload.release is not None
    assert payload.release.tag_name == "v1.2.3"
    assert payload.release.html_url == "https://github.com/example/example/releases/tag/v1.2.3"
    assert payload.release.body == "## What changed\n\n- Close #123"
    assert payload.release.draft is False
    assert payload.release.prerelease is False
    assert payload.release.published_at == datetime(2026, 11, 24, 5, 20, tzinfo=UTC)


def test_an_app_level_payload_without_repository_validates() -> None:
    """App-level payloads without a top-level repository validate cleanly (#4417)."""
    payload = GitHubWebhookPayload.model_validate(
        {
            "action": "created",
            "sender": {"login": "example-person"},
        },
    )

    assert payload.action == "created"
    assert payload.repository is None
    assert payload.sender is not None
    assert payload.sender.login == "example-person"
