"""Tests for the single `RoadmapStore.job_comment` writer, registry, and readers (#6200)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
    CONST_ROADMAP_JOB_COMMENT_MARKERS,
    CONST_ROADMAP_PRE_MERGE_MARKER,
    CONST_ROADMAP_STATUS_BLOCKED,
)
from devops_cli.github.client import IssueComment as ClientIssueComment
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.item_comments import held_comments
from devops_cli.roadmap.refine.refine import comments_without_jobs
from devops_cli.roadmap.repair import _unanswered
from devops_cli.roadmap.resolve import read_owner_decisions
from devops_cli.roadmap.stage.stage_rejected import reason_comment
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    classify_comment_job,
    is_registered_job_comment,
)
from devops_cli.roadmap.stores.comment_repeat import COMMENT_JOBS, comment_job
from devops_cli.roadmap.stores.job_comments import (
    format_job_comment,
    post_client_job_comment,
    write_job_comment,
)
from devops_cli.roadmap.stores.store import (
    CommentKind,
    CommentTarget,
    ImplementRecordKey,
    IssueComment,
    ItemField,
    JobComment,
)
from devops_cli.roadmap.trust import is_person_comment
from tests.support.fakes.github import API, github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake

NOW = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)


def test_job_comment_writes_to_issue_and_pr_with_hidden_key_line() -> None:
    """`RoadmapStore.job_comment` handles both issues and PRs and ends each body with the key line."""
    store = InMemoryRoadmapStore(clock=lambda: NOW)
    issue = store.seed_issue("an issue")
    pull = store.seed_pull("a pr", head_ref="feat/1-a")

    r1 = store.job_comment(
        CommentTarget.issue(issue),
        JobComment(
            job=CommentJob.STAGE, key=f"plan-{pull}", kind=CommentKind.STATE, body="Issue plan"
        ),
    )
    r2 = store.job_comment(
        CommentTarget.pull_request(pull),
        JobComment(
            job=CommentJob.IMPLEMENT_RUN, key="run-1", kind=CommentKind.EVENT, body="PR run"
        ),
    )

    assert r1.posted is True
    assert r2.posted is True
    issue_body = store.comments_on(issue)[0].body
    pr_body = store.comments_on(pull)[0].body
    assert issue_body.endswith("-->")
    assert pr_body.endswith("-->")
    assert "kind=state" in issue_body.splitlines()[-1]
    assert "kind=event" in pr_body.splitlines()[-1]


def test_state_edits_in_place_and_separates_jobs_with_same_key() -> None:
    """STATE edits the single comment for `(job, key)` in place and keeps distinct jobs apart."""
    store = InMemoryRoadmapStore(clock=lambda: NOW)
    pull = store.seed_pull("a pr", head_ref="feat/2-b")

    store.job_comment(
        CommentTarget.pull_request(pull),
        JobComment(job=CommentJob.FIX_CHECKS, key="lint", kind=CommentKind.STATE, body="v1"),
    )
    store.job_comment(
        CommentTarget.pull_request(pull),
        JobComment(job=CommentJob.FIX_CHECKS, key="lint", kind=CommentKind.STATE, body="v2"),
    )
    store.job_comment(
        CommentTarget.pull_request(pull),
        JobComment(job=CommentJob.REVIEW, key="lint", kind=CommentKind.STATE, body="review-v1"),
    )

    comments = store.comments_on(pull)
    assert len(comments) == 2
    assert "v2" in comments[0].body
    assert "review-v1" in comments[1].body


def test_event_deduplicates_by_sorted_facts_and_ignores_person_comments() -> None:
    """EVENT computes sorted-facts SHA-256 and does not repost after an intervening person comment."""
    store = InMemoryRoadmapStore(clock=lambda: NOW)
    issue = store.seed_issue("event dedup")

    store.job_comment(
        CommentTarget.issue(issue),
        JobComment(
            job=CommentJob.REFINE,
            key="wait-1",
            kind=CommentKind.EVENT,
            body="First wait",
            facts={"blocker": 12, "next_step": "blocked"},
        ),
    )
    store.as_actor("alice").person_comment(issue, "Person reply in between")
    second = store.job_comment(
        CommentTarget.issue(issue),
        JobComment(
            job=CommentJob.REFINE,
            key="wait-1",
            kind=CommentKind.EVENT,
            body="Reordered wait",
            facts={"next_step": "blocked", "blocker": 12},
        ),
    )

    assert second.posted is False
    assert len(store.comments_on(issue)) == 2


def test_comment_job_enum_derives_markers_and_comment_jobs() -> None:
    """One enum derives both marker lists and covers fix-checks, pr-conflicts, plan drift, release, implement run, and ai review."""
    jobs = {entry for entry in CommentJob}
    assert {
        CommentJob.FIX_CHECKS,
        CommentJob.PR_CONFLICTS,
        CommentJob.PLAN_DRIFT,
        CommentJob.RELEASE,
        CommentJob.IMPLEMENT_RUN,
        CommentJob.AI_REVIEW,
    } <= jobs
    assert [marker for marker, _ in COMMENT_JOBS] == list(CONST_ROADMAP_JOB_COMMENT_MARKERS)

    # A release comment posted under a person's token classifies as a job comment, not a person's comment.
    release_comment = IssueComment(
        body="<!-- devops roadmap release v1.0.0 released -->\nReleased in v1.0.0.",
        created_at=NOW,
        author_association="OWNER",
        author_login="alice",
    )
    assert comment_job(release_comment.body) is not None
    assert is_person_comment(release_comment, actor="service-bot") is False


def test_the_pre_merge_marker_classifies_as_the_pre_merge_job() -> None:
    """The hold comment of the steps before the merge classifies as its own job, so a later round
    edits it in place and the pull request keeps one comment (#8585)."""
    body = f"{CONST_ROADMAP_PRE_MERGE_MARKER}\n`openspec/changes/1-x/tasks.md`: Run the move."

    assert classify_comment_job(body) is not None
    assert classify_comment_job(body).job is CommentJob.PRE_MERGE
    assert comment_job(body) == (CONST_ROADMAP_PRE_MERGE_MARKER, "watch")


def test_readers_treat_marker_prose_in_person_comment_as_person() -> None:
    """A person comment mentioning a job marker in prose is never classified as a job comment."""
    prose = IssueComment(
        id=99,
        body="Note for docs: keep <!-- devops roadmap refine: next step --> concise.",
        created_at=NOW,
        author_association="OWNER",
        author_login="alice",
    )
    job_note = IssueComment(
        id=98,
        body=f"{CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER}\nStopped at tests.",
        created_at=NOW,
        author_association="MEMBER",
        author_login="service[bot]",
    )
    comments = [job_note, prose]
    (held_job, held_prose) = held_comments(comments)
    assert (held_job.by_person, held_prose.by_person) == (False, True)
    assert is_person_comment(prose, actor="service[bot]") is True
    assert comments_without_jobs(comments) == [prose]
    assert reason_comment(comments, service_login="service[bot]") == prose
    assert is_registered_job_comment(prose.body) is False
    assert _unanswered(comments, CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER) == ""
    decisions = read_owner_decisions(
        comments=[
            IssueComment(
                id=100,
                body='Owner decision 2026-12-01: "keep <!-- devops roadmap stage --> prose readable"',
                created_at=NOW,
                author_association="OWNER",
                author_login="alice",
            )
        ]
    )
    assert any(d.source == "comment" for d in decisions)


def test_writer_preserves_long_body_without_truncation() -> None:
    """Long bodies are written in full without truncation."""
    store = InMemoryRoadmapStore(clock=lambda: NOW)
    issue = store.seed_issue("long body")
    long_text = "x" * 100_000

    store.job_comment(
        CommentTarget.issue(issue),
        JobComment(job=CommentJob.STAGE, key="long", kind=CommentKind.EVENT, body=long_text),
    )

    stored = store.comments_on(issue)[0].body
    assert long_text in stored


def test_implement_stop_and_clear_keyed_by_job_and_retry_runs_once(
    monkeypatch: object,
) -> None:
    """Stop and stop-clear share `implement.job` key so `implement: retry` clears once and does not loop."""
    from devops_cli.roadmap.implement.implement import reset_retry_reads, retry_asked
    from devops_cli.roadmap.planned import PlannedChanges
    from devops_cli.roadmap.stop_clear import ClearLimits, clear_stops

    reset_retry_reads()

    store = InMemoryRoadmapStore(clock=lambda: NOW)
    num = store.seed_issue(
        "blocked item",
        body="Spec",
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    item = store.item(num)
    assert item is not None
    job_name = "runner-job-42"
    store.set_field(
        item,
        ItemField.STATUS,
        CONST_ROADMAP_STATUS_BLOCKED,
        marks={
            ImplementRecordKey.STOPPED: "tests",
            ImplementRecordKey.FAILURE: "provider",
            ImplementRecordKey.JOB: job_name,
            ImplementRecordKey.JOB_STATE: "failed",
        },
    )
    store.job_comment(
        CommentTarget.issue(num),
        JobComment(
            job=CommentJob.IMPLEMENT,
            key=job_name,
            kind=CommentKind.EVENT,
            body="Stopped at tests.",
            facts={"step": "tests", "failure": "test", "job": job_name},
        ),
    )
    store.as_actor("alice").person_comment(num, "implement: retry")
    assert retry_asked(store.comments_on(num)) is True

    clear_stops(
        store,
        planned=PlannedChanges("main", {}, {}),
        limits=ClearLimits(continuations=2),
    )
    comments = store.comments_on(num)
    assert retry_asked(comments) is False
    assert job_name in comments[-1].body.splitlines()[-1]


def test_a_job_comment_that_holds_a_content_line_of_the_body_fails_the_test() -> None:
    """The owner rule of 2026-11-17: a job posts nothing to a comment that its issue body holds.
    The store fake fails a test whose job comment repeats a content line of the body, and lets a
    blank line, a heading, a table rule, a hidden marker and an HTML tag pass (#6193)."""
    store = InMemoryRoadmapStore(clock=lambda: NOW)
    shared = "| :--- | :--- |\n\n### Result\n\n<details>\n\n</details>\n"
    issue = store.seed_issue("an issue", body=f"The scan covers each file.\n\n{shared}")

    posted = store.job_comment(
        CommentTarget.issue(issue),
        JobComment(job=CommentJob.STAGE, key="a", kind=CommentKind.EVENT, body=shared),
    )
    with pytest.raises(AssertionError, match=r"repeats the body: 'The scan covers each file\.'"):
        store.job_comment(
            CommentTarget.issue(issue),
            JobComment(
                job=CommentJob.STAGE,
                key="b",
                kind=CommentKind.EVENT,
                body="The change.\n\nThe scan covers each file.",
            ),
        )

    assert posted.posted is True


def test_a_state_comment_that_repeats_the_comment_of_another_login_writes_nothing(
    github_api: GitHubApiFake,
) -> None:
    """The writer through `GitHubClient` finds no state comment of its own login, and the repeat
    guard gives the same text that another login wrote. The client writer tells only whether it
    wrote, so the write returns False and sends no POST and no PATCH (#9613, #6194)."""
    comment = JobComment(
        job=CommentJob.FINDING_ISSUES, key="k", kind=CommentKind.STATE, body="same text"
    )
    listing = "/repos/octocat/Hello-World/issues/7/comments?per_page=100"
    github_api.route(
        "GET",
        listing,
        github_json(
            [
                {
                    "id": 3,
                    "body": format_job_comment(comment),
                    "user": {"login": "other"},
                    "created_at": NOW.isoformat(),
                }
            ]
        ),
    )

    posted = post_client_job_comment(
        "octocat/Hello-World",
        7,
        comment,
        client=get_github_session().client,
        actor="bot",
        now=NOW,
    )

    assert (posted, github_api.requested) == (False, [f"GET {API}{listing}"])


_PAGE = "https://github.com/octocat/Hello-World/issues/7#issuecomment-3"
_STATE = JobComment(
    job=CommentJob.FINDING_ISSUES, key="k", kind=CommentKind.STATE, body="same text"
)
_EPISODE_1 = JobComment(
    job=CommentJob.INCIDENT, key="k", kind=CommentKind.EVENT, body="same text", facts={"e": "1"}
)
_EPISODE_2 = JobComment(
    job=CommentJob.INCIDENT, key="k", kind=CommentKind.EVENT, body="same text", facts={"e": "2"}
)


def _write_as_bot(
    comment: JobComment, existing: list[ClientIssueComment]
) -> tuple[list[tuple[str | None, bool]], list[str]]:
    """Write `comment` as the login `bot` over the client comments `existing`. Return the URL and
    the posted flag that the writer gives to `make_result`, and the text of each create or edit.
    """
    results: list[tuple[str | None, bool]] = []
    written: list[str] = []
    write_job_comment(
        7,
        comment,
        list_comments=lambda: existing,
        create_comment=written.append,
        edit_comment=lambda _cid, rendered: written.append(rendered),
        actor="bot",
        now=NOW,
        make_result=lambda url, posted: results.append((url, posted)),
    )
    return results, written


@pytest.mark.parametrize(
    ("earlier", "login", "later"),
    [
        pytest.param(_STATE, "bot", _STATE, id="equal-state-comment"),
        pytest.param(_STATE, "other", _STATE, id="refused-state-repeat"),
        pytest.param(_EPISODE_1, "bot", _EPISODE_1, id="event-with-the-same-facts"),
        pytest.param(_EPISODE_1, "bot", _EPISODE_2, id="refused-event-repeat"),
    ],
)
def test_a_write_over_a_client_comment_gives_the_page_of_the_matched_comment(
    earlier: JobComment, login: str, later: JobComment
) -> None:
    """The writer finds `later` written in the client comment of `earlier`. GitHub lists that
    comment with its API address as `url` and its page as `html_url`. In each of 4 cases, the
    writer writes nothing and gives the page of that comment. Case 1 is an equal state comment.
    Case 2 is a state repeat of another login, which the repeat guard refuses. Case 3 is an
    event with the same facts. Case 4 is an event with other facts and the same text, which the
    repeat guard refuses (#9663)."""
    _, (text,) = _write_as_bot(earlier, [])
    listed = ClientIssueComment.model_validate(
        {
            "id": 3,
            "body": text,
            "user": {"login": login},
            "created_at": NOW.isoformat(),
            "url": f"{API}/repos/octocat/Hello-World/issues/comments/3",
            "html_url": _PAGE,
        }
    )

    assert _write_as_bot(later, [listed]) == ([(_PAGE, False)], [])
