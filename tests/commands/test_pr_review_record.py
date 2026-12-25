"""CLI tests for `devops pr review-record` and `devops pr review-records` (#9735)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from devops_cli.ai.personas import Persona
from devops_cli.github.review_records import ReviewRecord, ReviewVerdict, format_review_record_body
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
    route_pull_request,
)

_REPO = "owner/repo"
_SHA1 = "a" * 40
_SHA2 = "b" * 40


def _make_record_comment(
    cid: int, *, head: str, verdict: ReviewVerdict, lens: Persona, author: str = "devops-bot"
) -> dict[str, Any]:
    body = format_job_comment(
        JobComment(
            job=CommentJob.PR_REVIEW_RECORD,
            kind=CommentKind.STATE,
            key=head,
            body=format_review_record_body(
                head,
                [ReviewRecord(head=head, verdict=verdict, lens=lens, commands=("uv run pytest",))],
            ),
        )
    )
    return {
        "id": cid,
        "body": body,
        "html_url": f"https://github.com/{_REPO}/pull/42#issuecomment-{cid}",
        "user": {"login": author},
        "author_association": "OWNER",
        "created_at": "2026-12-14T00:00:00Z",
    }


def test_pr_review_record_cli_posts_registered_comment_and_deduplicates_repeat(
    cli: Callable[..., Any], github_api: GitHubApiFake
) -> None:
    """`devops pr review-record` posts one registered comment holding head, verdict, lens, and
    commands, and a repeat run sends no second POST."""
    route_pull_request(
        github_api, _REPO, 42, pull_request_payload(title="feat: example", head_sha=_SHA1)
    )
    github_api.route("GET", "/user", github_json({"login": "devops-bot"}))

    stored: list[dict[str, Any]] = []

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
                    "id": 201,
                    "body": payload["body"],
                    "html_url": f"https://github.com/{_REPO}/pull/42#issuecomment-201",
                    "user": {"login": "devops-bot"},
                }
            )
            return github_json(stored[-1], status=201)
        return None

    github_api.serve(handle)

    args = [
        "pr",
        "review-record",
        "42",
        "--repo",
        _REPO,
        "--head",
        _SHA1,
        "--verdict",
        "clean",
        "--lens",
        "devsecops",
        "--command",
        "uv run pytest",
    ]
    res1 = cli(*args)
    res2 = cli(*args)

    assert res1.exit_code == 0, res1.output
    assert res2.exit_code == 0, res2.output

    posts = [req for req in github_api.sent if req.method == "POST"]
    assert len(posts) == 1
    assert posts[0].url.path == f"/repos/{_REPO}/issues/42/comments"
    posted_body = json.loads(posts[0].content)["body"]
    assert all(token in posted_body for token in (_SHA1, "clean", "devsecops", "uv run pytest"))
    spec = classify_comment_job(posted_body)
    assert spec is not None
    assert spec.job is CommentJob.PR_REVIEW_RECORD


def test_pr_review_records_cli_json_filters_stale_and_counts_distinct_clean_lenses(
    cli: Callable[..., Any], github_api: GitHubApiFake
) -> None:
    """`devops pr review-records 42 --json` returns current-head records, marks old-head records
    stale, counts distinct clean lenses, and returns 0 when all records are stale."""
    route_pull_request(
        github_api, _REPO, 42, pull_request_payload(title="feat: example", head_sha=_SHA2)
    )
    comments = [
        _make_record_comment(1, head=_SHA1, verdict=ReviewVerdict.CLEAN, lens=Persona.ARCHITECT),
        _make_record_comment(
            2, head=_SHA2, verdict=ReviewVerdict.CLEAN, lens=Persona.DEVSECOPS, author="bot-a"
        ),
        _make_record_comment(
            3, head=_SHA2, verdict=ReviewVerdict.CLEAN, lens=Persona.DEVSECOPS, author="bot-b"
        ),
        _make_record_comment(
            4, head=_SHA2, verdict=ReviewVerdict.CLEAN, lens=Persona.QA, author="bot-c"
        ),
    ]
    github_api.route(
        "GET", f"/repos/{_REPO}/issues/42/comments?per_page=100", github_json(comments)
    )

    res = cli("pr", "review-records", "42", "--repo", _REPO, "--json")
    assert res.exit_code == 0, res.output
    data = json.loads(res.stdout)
    assert data["head"] == _SHA2
    assert data["clean_lens_count"] == 2
    assert data["clean_lenses"] == ["devsecops", "qa"]
    assert all(rec["head"] == _SHA2 and not rec["stale"] for rec in data["records"])
    assert len(data["stale_records"]) == 1
    assert data["stale_records"][0]["head"] == _SHA1
    assert data["stale_records"][0]["stale"] is True


def test_pr_review_records_cli_all_stale_after_push_gives_zero_clean(
    cli: Callable[..., Any], github_api: GitHubApiFake
) -> None:
    """When only an older head has a clean record, `clean_lens_count` is 0 and the old record
    appears under `stale_records`."""
    route_pull_request(
        github_api, _REPO, 42, pull_request_payload(title="feat: example", head_sha=_SHA2)
    )
    comments = [
        _make_record_comment(1, head=_SHA1, verdict=ReviewVerdict.CLEAN, lens=Persona.DEVSECOPS),
    ]
    github_api.route(
        "GET", f"/repos/{_REPO}/issues/42/comments?per_page=100", github_json(comments)
    )

    res = cli("pr", "review-records", "42", "--repo", _REPO, "--json")
    assert res.exit_code == 0, res.output
    data = json.loads(res.stdout)
    assert data["records"] == []
    assert data["clean_lens_count"] == 0
    assert data["clean_lenses"] == []
    assert len(data["stale_records"]) == 1
    assert data["stale_records"][0]["stale"] is True


def test_pr_review_record_and_records_dry_run_send_no_requests(
    cli: Callable[..., Any], github_api: GitHubApiFake
) -> None:
    """`--dry-run` prints planned requests and sends zero GitHub API calls."""
    res1 = cli(
        "pr",
        "review-record",
        "42",
        "--repo",
        _REPO,
        "--head",
        _SHA1,
        "--verdict",
        "clean",
        "--lens",
        "devsecops",
        "--dry-run",
    )
    res2 = cli("pr", "review-records", "42", "--repo", _REPO, "--dry-run")

    assert res1.exit_code == 0, res1.output
    assert res2.exit_code == 0, res2.output
    assert github_api.sent == []


def test_pr_review_record_rejects_invalid_verdict_and_lens_and_renders_table(
    cli: Callable[..., Any], github_api: GitHubApiFake
) -> None:
    """Invalid verdict or lens fails with a validation error; non-JSON `review-records` prints a table."""
    bad_verdict = cli(
        "pr",
        "review-record",
        "42",
        "--repo",
        _REPO,
        "--head",
        _SHA1,
        "--verdict",
        "unknown",
        "--lens",
        "devsecops",
    )
    bad_lens = cli(
        "pr",
        "review-record",
        "42",
        "--repo",
        _REPO,
        "--head",
        _SHA1,
        "--verdict",
        "clean",
        "--lens",
        "made-up-lens",
    )
    assert bad_verdict.exit_code != 0
    assert bad_lens.exit_code != 0

    route_pull_request(
        github_api, _REPO, 42, pull_request_payload(title="feat: example", head_sha=_SHA2)
    )
    github_api.route(
        "GET",
        f"/repos/{_REPO}/issues/42/comments?per_page=100",
        github_json(
            [_make_record_comment(1, head=_SHA2, verdict=ReviewVerdict.CLEAN, lens=Persona.QA)]
        ),
    )
    table_res = cli("pr", "review-records", "42", "--repo", _REPO)
    assert table_res.exit_code == 0, table_res.output
    assert "qa" in table_res.output
