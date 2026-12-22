"""Pull request review record formatting, parsing, writer, and reader tests (#9735)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from devops_cli.ai.personas import Persona
from devops_cli.exceptions import ValidationError
from devops_cli.github.review_records import (
    ReviewVerdict,
    format_review_record_body,
    parse_review_record,
    read_pr_review_records,
    record_pr_review,
)
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    JobComment,
    classify_comment_job,
)
from devops_cli.roadmap.stores.job_comments import format_job_comment
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    pull_request_payload,
    review_record_comment,
    route_pull_request,
)

_REPO = "owner/repo"
_SHA1 = "1" * 40
_SHA2 = "2" * 40


def test_format_and_parse_review_record_round_trips_and_classifies_job() -> None:
    """A formatted review record names head, verdict, lens, and commands, parses back cleanly,
    and is classified as `CommentJob.PR_REVIEW_RECORD`."""
    rendered = format_job_comment(
        JobComment(
            job=CommentJob.PR_REVIEW_RECORD,
            kind=CommentKind.STATE,
            key=f"{_SHA1}:devsecops",
            body=format_review_record_body(
                _SHA1,
                ReviewVerdict.CLEAN,
                Persona.DEVSECOPS,
                ("uv run pytest", "uv run ruff check"),
            ),
        )
    )

    spec = classify_comment_job(rendered)
    assert spec is not None
    assert spec.job is CommentJob.PR_REVIEW_RECORD

    parsed = parse_review_record(rendered, author="reviewer-a", comment_id=7)
    assert parsed is not None
    assert (
        parsed.head,
        parsed.verdict,
        parsed.lens,
        parsed.commands,
        parsed.author,
        parsed.comment_id,
    ) == (
        _SHA1,
        ReviewVerdict.CLEAN,
        Persona.DEVSECOPS,
        ("uv run pytest", "uv run ruff check"),
        "reviewer-a",
        7,
    )
    assert parse_review_record("not a review record") is None


def test_record_pr_review_posts_once_and_updates_in_place_for_same_head_and_lens(
    github_api: GitHubApiFake,
) -> None:
    """Writing a record for `(head, lens)` posts once; repeating with the same login sends no
    second POST, and changing commands edits the existing comment via PATCH."""
    route_pull_request(
        github_api, _REPO, 42, pull_request_payload(title="feat: example", head_sha=_SHA1)
    )
    github_api.route("GET", "/user", github_json({"login": "devops-bot"}))

    stored: list[dict[str, object]] = []

    def handle(request: object) -> object | None:
        method = str(getattr(request, "method", ""))
        url = str(getattr(request, "url", ""))
        if method == "GET" and url.endswith(f"/repos/{_REPO}/pulls/42"):
            return github_json(pull_request_payload(title="feat: example", head_sha=_SHA1))
        if method == "GET" and f"/repos/{_REPO}/issues/42/comments" in url:
            return github_json(stored)
        if method == "POST" and url.endswith(f"/repos/{_REPO}/issues/42/comments"):
            payload = json.loads(getattr(request, "content", b"{}"))
            stored.append(
                {
                    "id": 101,
                    "body": payload["body"],
                    "html_url": f"https://github.com/{_REPO}/pull/42#issuecomment-101",
                    "user": {"login": "devops-bot"},
                }
            )
            return github_json(stored[-1], status=201)
        if method == "PATCH" and url.endswith(f"/repos/{_REPO}/issues/comments/101"):
            payload = json.loads(getattr(request, "content", b"{}"))
            stored[0]["body"] = payload["body"]
            return github_json(stored[0])
        return None

    github_api.serve(handle)

    first = record_pr_review(
        _REPO,
        42,
        head=_SHA1,
        verdict=ReviewVerdict.CLEAN,
        lens=Persona.DEVSECOPS,
        commands=("uv run pytest",),
    )
    second = record_pr_review(
        _REPO,
        42,
        head=_SHA1,
        verdict=ReviewVerdict.CLEAN,
        lens=Persona.DEVSECOPS,
        commands=("uv run pytest",),
    )
    third = record_pr_review(
        _REPO,
        42,
        head=_SHA1,
        verdict=ReviewVerdict.DEFECTS,
        lens=Persona.DEVSECOPS,
        commands=("uv run pytest", "uv run mypy"),
    )

    posts = [req for req in github_api.sent if req.method == "POST"]
    patches = [req for req in github_api.sent if req.method == "PATCH"]
    assert (first, second, third) == (True, False, True)
    assert (len(posts), len(patches)) == (1, 1)
    assert len(stored) == 1
    assert "defects" in str(stored[0]["body"])


def test_record_pr_review_refuses_head_mismatch(github_api: GitHubApiFake) -> None:
    """Recording a review for a SHA that does not match the pull request head raises ValidationError."""
    route_pull_request(
        github_api, _REPO, 42, pull_request_payload(title="feat: example", head_sha=_SHA2)
    )
    with pytest.raises(ValidationError, match=_SHA2):
        record_pr_review(_REPO, 42, head=_SHA1, verdict=ReviewVerdict.CLEAN, lens=Persona.QA)


def test_read_pr_review_records_separates_current_from_stale_and_deduplicates_clean_lenses(
    github_api: GitHubApiFake,
) -> None:
    """Current-head records are kept, old-head records are marked stale, duplicate clean lenses
    count once, and `defects` records do not count as clean."""
    route_pull_request(
        github_api, _REPO, 42, pull_request_payload(title="feat: example", head_sha=_SHA2)
    )
    comments = [
        review_record_comment(1, head=_SHA1, verdict=ReviewVerdict.CLEAN, lens=Persona.ARCHITECT),
        review_record_comment(
            2, head=_SHA2, verdict=ReviewVerdict.CLEAN, lens=Persona.DEVSECOPS, author="reviewer-a"
        ),
        review_record_comment(
            3, head=_SHA2, verdict=ReviewVerdict.CLEAN, lens=Persona.DEVSECOPS, author="reviewer-b"
        ),
        review_record_comment(
            4, head=_SHA2, verdict=ReviewVerdict.CLEAN, lens=Persona.QA, author="reviewer-c"
        ),
        review_record_comment(
            5, head=_SHA2, verdict=ReviewVerdict.DEFECTS, lens=Persona.PM, author="reviewer-d"
        ),
        {"id": 6, "body": "Regular human comment", "user": {"login": "alice"}},
    ]
    github_api.route(
        "GET", f"/repos/{_REPO}/issues/42/comments?per_page=100", github_json(comments)
    )

    summary = read_pr_review_records(_REPO, 42)
    assert summary.head == _SHA2
    assert len(summary.records) == 4
    assert all(not r.stale for r in summary.records)
    assert len(summary.stale_records) == 1
    assert summary.stale_records[0].head == _SHA1
    assert summary.stale_records[0].stale is True
    assert summary.clean_lenses == ("devsecops", "qa")
    assert summary.clean_lens_count == 2


def test_list_issue_comments_and_read_pr_review_records_carry_updated_at(
    github_api: GitHubApiFake,
) -> None:
    """`list_issue_comments` reads `updated_at` into `IssueComment`, and `read_pr_review_records`
    carries that `updated_at` into `ReviewRecord` (#9907)."""
    from devops_cli.github.session import get_github_session

    route_pull_request(
        github_api, _REPO, 42, pull_request_payload(title="feat: example", head_sha=_SHA2)
    )
    edited = review_record_comment(10, head=_SHA2, verdict=ReviewVerdict.DEFECTS, lens=Persona.QA)
    edited["created_at"] = "2026-12-14T10:00:00Z"
    edited["updated_at"] = "2026-12-14T12:30:00Z"
    github_api.route(
        "GET", f"/repos/{_REPO}/issues/42/comments?per_page=100", github_json([edited])
    )

    expected_updated = datetime(2026, 12, 14, 12, 30, 0, tzinfo=UTC)
    comments = get_github_session().client.list_issue_comments(_REPO, 42)
    assert len(comments) == 1
    assert comments[0].updated_at == expected_updated

    summary = read_pr_review_records(_REPO, 42)
    assert len(summary.records) == 1
    assert summary.records[0].updated_at == expected_updated


def test_record_pr_review_posts_new_head_with_identical_verdict_lens_and_commands(
    github_api: GitHubApiFake,
) -> None:
    """Changing the pull request head SHA posts a new review record even when verdict, lens, and
    commands match an earlier record within 7 days, while repeating the new head stays idempotent
    (#11028)."""
    current_head = _SHA1
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    stored: list[dict[str, object]] = []

    github_api.route("GET", "/user", github_json({"login": "devops-bot"}))

    def handle(request: object) -> object | None:
        method = str(getattr(request, "method", ""))
        url = str(getattr(request, "url", ""))
        if method == "GET" and url.endswith(f"/repos/{_REPO}/pulls/42"):
            return github_json(pull_request_payload(title="feat: example", head_sha=current_head))
        if method == "GET" and f"/repos/{_REPO}/issues/42/comments" in url:
            return github_json(stored)
        if method == "POST" and url.endswith(f"/repos/{_REPO}/issues/42/comments"):
            payload = json.loads(getattr(request, "content", b"{}"))
            comment_id = 200 + len(stored) + 1
            stored.append(
                {
                    "id": comment_id,
                    "body": payload["body"],
                    "html_url": f"https://github.com/{_REPO}/pull/42#issuecomment-{comment_id}",
                    "user": {"login": "devops-bot"},
                    "created_at": now,
                    "updated_at": now,
                }
            )
            return github_json(stored[-1], status=201)
        return None

    github_api.serve(handle)

    first = record_pr_review(
        _REPO,
        42,
        head=_SHA1,
        verdict=ReviewVerdict.CLEAN,
        lens=Persona.ARCHITECT,
        commands=("uv run pytest",),
    )

    current_head = _SHA2
    second = record_pr_review(
        _REPO,
        42,
        head=_SHA2,
        verdict=ReviewVerdict.CLEAN,
        lens=Persona.ARCHITECT,
        commands=("uv run pytest",),
    )
    third = record_pr_review(
        _REPO,
        42,
        head=_SHA2,
        verdict=ReviewVerdict.CLEAN,
        lens=Persona.ARCHITECT,
        commands=("uv run pytest",),
    )

    posts = [req for req in github_api.sent if req.method == "POST"]
    assert (first, second, third) == (True, True, False)
    assert len(posts) == 2
    assert _SHA1 in str(stored[0]["body"])
    assert _SHA2 in str(stored[1]["body"])
    assert f"{_SHA2}:architect" in str(stored[1]["body"])
