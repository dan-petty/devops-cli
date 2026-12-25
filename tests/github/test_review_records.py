"""Pull request review record formatting, parsing, writer, and reader tests (#9735)."""

from __future__ import annotations

import itertools
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from devops_cli.ai.personas import Persona
from devops_cli.config.constants import (
    CONST_PR_REVIEW_RECORD_DATA_PREFIX,
    CONST_PR_REVIEW_RECORD_MARKER,
)
from devops_cli.exceptions import ValidationError
from devops_cli.github.review_records import (
    ReviewRecord,
    ReviewRecordsSummary,
    ReviewVerdict,
    format_review_record_body,
    open_defect_lenses,
    parse_review_records,
    read_pr_review_records,
    record_last_write,
    record_pr_review,
)
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    JobComment,
    classify_comment_job,
)
from devops_cli.roadmap.stores.job_comments import format_job_comment
from devops_cli.telemetry import ContextPropagatingThreadPoolExecutor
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
            key=_SHA1,
            body=format_review_record_body(
                _SHA1,
                [
                    ReviewRecord(
                        head=_SHA1,
                        verdict=ReviewVerdict.CLEAN,
                        lens=Persona.DEVSECOPS,
                        commands=("uv run pytest", "uv run ruff check"),
                    )
                ],
            ),
        )
    )

    spec = classify_comment_job(rendered)
    assert spec is not None
    assert spec.job is CommentJob.PR_REVIEW_RECORD

    (parsed,) = parse_review_records(rendered, author="reviewer-a", comment_id=7)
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
    assert parse_review_records("not a review record") == ()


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


@pytest.mark.parametrize(
    ("author", "association", "lenses"),
    [
        ("maintainer", "OWNER", ("qa",)),
        ("maintainer", "MEMBER", ("qa",)),
        ("maintainer", "COLLABORATOR", ("qa",)),
        ("devops-roadmap[bot]", "CONTRIBUTOR", ("qa",)),
        ("devops-roadmap", "CONTRIBUTOR", ()),
        ("other-app[bot]", "CONTRIBUTOR", ()),
        ("visitor", "NONE", ()),
    ],
)
def test_only_an_account_with_write_access_or_the_app_gives_a_record(
    author: str,
    association: str,
    lenses: tuple[str, ...],
    github_api: GitHubApiFake,
    config: Callable[..., None],
) -> None:
    """Any account can comment on a public repository, so the reader takes a record only from an
    account with write access and from the bot of the Service App (#11455)."""
    config(service={"github_app": {"slug": "devops-roadmap"}})
    comment = review_record_comment(
        1,
        head=_SHA1,
        verdict=ReviewVerdict.CLEAN,
        lens=Persona.QA,
        author=author,
        association=association,
    )
    older = review_record_comment(
        2,
        head=_SHA2,
        verdict=ReviewVerdict.CLEAN,
        lens=Persona.QA,
        author=author,
        association=association,
    )
    github_api.route(
        "GET", f"/repos/{_REPO}/issues/42/comments?per_page=100", github_json([comment, older])
    )

    summary = read_pr_review_records(_REPO, 42, head=_SHA1)

    assert (summary.clean_lenses, len(summary.stale_records)) == (lenses, len(lenses))


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param("{" + '"head": ' + "9" * 5000 + "}", id="integer with too many digits"),
        pytest.param("[" * 200_000, id="too many levels"),
        pytest.param(
            f'{{"head": "{_SHA1}", "verdict": "clean", "lens": "qa", "commands": 5}}',
            id="commands are no list",
        ),
        pytest.param(
            f'{{"head": "{_SHA1}", "verdict": "clean", "lens": "qa", "recorded_at": "0001-01-01T00:00:00+14:00"}}',
            id="time before the first year in UTC",
        ),
    ],
)
def test_a_payload_that_cannot_be_read_gives_no_record(payload: str) -> None:
    """A hidden line that the reader cannot parse raises nothing and gives no record, and a good
    line of the same comment stays (#11455)."""
    good = ReviewRecord(head=_SHA1, verdict=ReviewVerdict.CLEAN, lens=Persona.AUDITOR)
    body = "\n".join(
        [
            CONST_PR_REVIEW_RECORD_MARKER,
            f"{CONST_PR_REVIEW_RECORD_DATA_PREFIX}{payload} -->",
            format_review_record_body(_SHA1, [good]),
        ]
    )

    assert [record.lens for record in parse_review_records(body)] == [Persona.AUDITOR]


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
    assert f"key={_SHA2} -->" in str(stored[1]["body"])


_NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def _serve_comments(github_api: GitHubApiFake, *stored: dict[str, Any]) -> list[dict[str, Any]]:
    """Serve pull request 42 at `_SHA1` with a comment list that takes a `POST` and a `PATCH`.

    Each write sets the `updated_at` of the whole comment, as GitHub does. The first write is at
    `_NOW`, and each later write is one minute after the write before it.
    """
    comments = list(stored)
    minutes = itertools.count()
    github_api.route("GET", "/user", github_json({"login": "devops-bot"}))

    def handle(request: Any) -> object | None:
        path = request.url.path
        if request.method == "GET" and path == f"/repos/{_REPO}/pulls/42":
            return github_json(pull_request_payload(title="feat: example", head_sha=_SHA1))
        if request.method == "GET" and path == f"/repos/{_REPO}/issues/42/comments":
            return github_json(comments)
        if request.method not in {"POST", "PATCH"}:
            return None
        written = {"updated_at": (_NOW + timedelta(minutes=next(minutes))).isoformat()}
        if path == f"/repos/{_REPO}/issues/42/comments":
            written |= {"body": json.loads(request.content)["body"]}
            written |= {"user": {"login": "devops-bot"}, "author_association": "OWNER"}
            comments.append({"id": 300 + len(comments), **written})
            return github_json(comments[-1], status=201)
        edited = next(c for c in comments if path.endswith(f"/issues/comments/{c['id']}"))
        edited.update(written, body=json.loads(request.content)["body"])
        return github_json(edited)

    github_api.serve(handle)
    return comments


def _record(lens: Persona, verdict: ReviewVerdict) -> bool:
    return record_pr_review(
        _REPO,
        42,
        head=_SHA1,
        verdict=verdict,
        lens=lens,
        commands=("git show --stat",),
    )


def test_two_lenses_on_one_head_share_one_comment(github_api: GitHubApiFake) -> None:
    """The record of a second lens edits the comment of the head and keeps the first record, and a
    back-to-back repeat writes nothing (#11191, #11197)."""
    comments = _serve_comments(github_api)

    written = [
        _record(Persona.QA, ReviewVerdict.CLEAN),
        _record(Persona.QA, ReviewVerdict.CLEAN),
        _record(Persona.AUDITOR, ReviewVerdict.CLEAN),
        _record(Persona.AUDITOR, ReviewVerdict.CLEAN),
    ]

    assert written == [True, False, True, False]
    assert [r.method for r in github_api.sent if r.method in {"POST", "PATCH"}] == ["POST", "PATCH"]
    assert len(comments) == 1
    summary = read_pr_review_records(_REPO, 42)
    assert summary.clean_lenses == ("auditor", "qa")
    assert {(r.lens, r.updated_at) for r in summary.records} == {
        (Persona.QA, _NOW),
        (Persona.AUDITOR, _NOW + timedelta(minutes=1)),
    }


def test_a_repeated_defects_record_after_another_lens_becomes_newest_and_reopens(
    github_api: GitHubApiFake,
) -> None:
    """When `qa` records `defects`, `auditor` records `clean`, and `qa` repeats `defects`, the
    repeated record moves to the front with the newest time, a back-to-back repeat sends no write,
    and a later `clean` record clears the defect (#11197)."""
    from devops_cli.github.merge_readiness import ReadinessOptions, _judge_defects, _Reads, _Verdict

    _serve_comments(github_api)

    def defect_state() -> str:
        verdict = _Verdict()
        reads = _Reads(
            options=ReadinessOptions(),
            runner=lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unexpected gh")),
            session=None,
        )
        _judge_defects(verdict, _SHA1, 42, "owner", "repo", reads)
        return verdict.defect_state

    assert _record(Persona.QA, ReviewVerdict.DEFECTS) is True
    assert _record(Persona.AUDITOR, ReviewVerdict.CLEAN) is True
    assert defect_state() == "clear"

    assert _record(Persona.QA, ReviewVerdict.DEFECTS) is True
    assert _record(Persona.QA, ReviewVerdict.DEFECTS) is False
    records = read_pr_review_records(_REPO, 42).records
    assert [(r.lens, r.verdict, r.updated_at) for r in records] == [
        (Persona.QA, ReviewVerdict.DEFECTS, _NOW + timedelta(minutes=2)),
        (Persona.AUDITOR, ReviewVerdict.CLEAN, _NOW + timedelta(minutes=1)),
    ]
    assert defect_state() == "open"

    assert _record(Persona.QA, ReviewVerdict.CLEAN) is True
    assert defect_state() == "clear"


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (ReviewVerdict.CLEAN, ReviewVerdict.DEFECTS),
        (ReviewVerdict.DEFECTS, ReviewVerdict.CLEAN),
    ],
)
def test_the_newest_record_of_a_shared_comment_comes_first_with_its_own_time(
    github_api: GitHubApiFake, first: ReviewVerdict, second: ReviewVerdict
) -> None:
    """Records of one comment keep separate times, so the merge check still finds the last verdict,
    although GitHub gives the comment one `updated_at` (#11191)."""
    _serve_comments(github_api)
    _record(Persona.QA, first)
    _record(Persona.AUDITOR, second)

    records = read_pr_review_records(_REPO, 42).records

    assert [(r.verdict, r.updated_at) for r in records] == [
        (second, _NOW + timedelta(minutes=1)),
        (first, _NOW),
    ]


def test_a_changed_verdict_replaces_only_the_record_of_its_lens(github_api: GitHubApiFake) -> None:
    """A later verdict of one lens replaces the record of that lens and no other (#11191)."""
    _serve_comments(github_api)
    _record(Persona.QA, ReviewVerdict.DEFECTS)
    _record(Persona.AUDITOR, ReviewVerdict.CLEAN)
    _record(Persona.QA, ReviewVerdict.CLEAN)

    records = read_pr_review_records(_REPO, 42).records

    assert [(r.lens, r.verdict) for r in records] == [
        (Persona.QA, ReviewVerdict.CLEAN),
        (Persona.AUDITOR, ReviewVerdict.CLEAN),
    ]


def test_a_comment_of_another_login_is_not_edited(github_api: GitHubApiFake) -> None:
    """Each login writes its own comment, and the reader counts the lenses of both (#11191)."""
    comments = _serve_comments(
        github_api,
        review_record_comment(
            7, head=_SHA1, verdict=ReviewVerdict.CLEAN, lens=Persona.QA, author="reviewer-b"
        ),
    )

    _record(Persona.AUDITOR, ReviewVerdict.CLEAN)

    assert [c["user"]["login"] for c in comments] == ["reviewer-b", "devops-bot"]
    assert read_pr_review_records(_REPO, 42).clean_lenses == ("auditor", "qa")


def test_a_defect_replaces_the_clean_record_of_an_older_one_lens_comment(
    github_api: GitHubApiFake,
) -> None:
    """A `defects` record in the shared comment ends the clean record that the same login and lens
    has in a comment of its own, so that lens no longer counts as clean (#11191)."""
    older = review_record_comment(
        7, head=_SHA1, verdict=ReviewVerdict.CLEAN, lens=Persona.QA, author="devops-bot"
    )
    older["body"] = str(older["body"]).replace(f"key={_SHA1} -->", f"key={_SHA1}:qa -->")
    comments = _serve_comments(github_api, older)

    _record(Persona.QA, ReviewVerdict.DEFECTS)
    _record(Persona.AUDITOR, ReviewVerdict.CLEAN)

    assert len(comments) == 2
    assert read_pr_review_records(_REPO, 42).clean_lenses == ("auditor",)


def test_a_record_time_with_no_zone_is_read_as_utc(github_api: GitHubApiFake) -> None:
    """A hand-edited time with no zone does not stop the reader (#11191)."""
    comments = _serve_comments(github_api)
    _record(Persona.QA, ReviewVerdict.DEFECTS)
    _record(Persona.AUDITOR, ReviewVerdict.CLEAN)
    body = str(comments[0]["body"])
    comments[0]["body"] = body.replace(_NOW.isoformat(), _NOW.replace(tzinfo=None).isoformat())
    assert comments[0]["body"] != body

    records = read_pr_review_records(_REPO, 42).records

    assert [r.updated_at for r in records] == [_NOW + timedelta(minutes=1), _NOW]


@pytest.mark.real_sleep
def test_writers_at_the_same_time_lose_no_record(github_api: GitHubApiFake) -> None:
    """Reviewers that record at the same time take turns, so the comment holds each lens (#11191)."""
    comments = _serve_comments(github_api)

    with ContextPropagatingThreadPoolExecutor(max_workers=len(Persona)) as pool:
        list(pool.map(lambda lens: _record(lens, ReviewVerdict.CLEAN), Persona))

    assert len(comments) == 1
    assert read_pr_review_records(_REPO, 42).clean_lens_count == len(Persona)


def _record_at(
    lens: Persona,
    verdict: ReviewVerdict,
    at: datetime,
    *,
    head: str = _SHA1,
    stale: bool = False,
) -> ReviewRecord:
    """One review record of `lens` on `head` with the last-write time `at`."""
    return ReviewRecord(head=head, verdict=verdict, lens=lens, updated_at=at, stale=stale)


def _summary(*records: ReviewRecord, head: str = _SHA1) -> ReviewRecordsSummary:
    return ReviewRecordsSummary(pull_request=42, repo=_REPO, head=head, records=tuple(records))


def test_open_defect_lenses_holds_for_a_current_head_defects_record() -> None:
    summary = _summary(
        _record_at(Persona.CHALLENGER, ReviewVerdict.DEFECTS, _NOW),
        _record_at(Persona.QA, ReviewVerdict.CLEAN, _NOW),
    )

    assert open_defect_lenses(summary, _SHA1) == ("challenger",)


def test_open_defect_lenses_ignores_an_older_head_and_a_stale_record() -> None:
    older = _summary(
        _record_at(Persona.CHALLENGER, ReviewVerdict.DEFECTS, _NOW, head=_SHA2), head=_SHA1
    )
    stale = _summary(
        _record_at(Persona.CHALLENGER, ReviewVerdict.DEFECTS, _NOW, stale=True), head=_SHA1
    )

    assert (open_defect_lenses(older, _SHA1), open_defect_lenses(stale, _SHA1)) == ((), ())


def test_open_defect_lenses_clears_after_a_later_clean_record_of_the_same_lens() -> None:
    summary = _summary(
        _record_at(Persona.CHALLENGER, ReviewVerdict.DEFECTS, _NOW),
        _record_at(Persona.CHALLENGER, ReviewVerdict.CLEAN, _NOW + timedelta(minutes=1)),
    )

    assert open_defect_lenses(summary, _SHA1) == ()


def test_open_defect_lenses_keeps_the_lens_open_for_a_clean_record_of_another_lens() -> None:
    summary = _summary(
        _record_at(Persona.CHALLENGER, ReviewVerdict.DEFECTS, _NOW),
        _record_at(Persona.QA, ReviewVerdict.CLEAN, _NOW + timedelta(minutes=1)),
    )

    assert open_defect_lenses(summary, _SHA1) == ("challenger",)


def test_open_defect_lenses_holds_on_equal_times_for_defects_and_clean() -> None:
    summary = _summary(
        _record_at(Persona.CHALLENGER, ReviewVerdict.DEFECTS, _NOW),
        _record_at(Persona.CHALLENGER, ReviewVerdict.CLEAN, _NOW),
    )

    assert open_defect_lenses(summary, _SHA1) == ("challenger",)


def test_open_defect_lenses_takes_the_latest_time_and_not_the_last_comment() -> None:
    """An older comment that its author edited to `defects` comes first in the list and holds."""
    summary = _summary(
        _record_at(Persona.CHALLENGER, ReviewVerdict.DEFECTS, _NOW + timedelta(minutes=1)),
        _record_at(Persona.CHALLENGER, ReviewVerdict.CLEAN, _NOW),
    )

    assert open_defect_lenses(summary, _SHA1) == ("challenger",)


def test_open_defect_lenses_answers_empty_with_no_records() -> None:
    assert (open_defect_lenses(None, _SHA1), open_defect_lenses(_summary(), _SHA1)) == ((), ())


def test_record_last_write_prefers_updated_at_and_takes_utc() -> None:
    both = ReviewRecord(
        head=_SHA1,
        verdict=ReviewVerdict.CLEAN,
        lens=Persona.QA,
        created_at=_NOW,
        updated_at=_NOW + timedelta(hours=1),
    )
    created_only = ReviewRecord(
        head=_SHA1, verdict=ReviewVerdict.CLEAN, lens=Persona.QA, created_at=_NOW
    )
    no_time = ReviewRecord(head=_SHA1, verdict=ReviewVerdict.CLEAN, lens=Persona.QA)

    assert (
        record_last_write(both),
        record_last_write(created_only),
        record_last_write(no_time),
    ) == (_NOW + timedelta(hours=1), _NOW, datetime.min.replace(tzinfo=UTC))
