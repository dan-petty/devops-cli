"""Pull request head-bound review records written and read through the GitHub session (#9735)."""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from enum import StrEnum
from functools import partial
from pathlib import Path

from filelock import FileLock
from platformdirs import user_cache_dir
from pydantic import BaseModel, ConfigDict

from devops_cli.ai.personas import Persona
from devops_cli.config.constants import (
    CONST_APP_NAME,
    CONST_PR_REVIEW_RECORD_DATA_PREFIX,
    CONST_PR_REVIEW_RECORD_MARKER,
)
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import ValidationError
from devops_cli.github.client import GitHubClient, IssueComment
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    JobComment,
    classify_comment_job,
)
from devops_cli.roadmap.stores.job_comments import post_client_job_comment
from devops_cli.roadmap.trust import trusted_replies

_RECORD_LOCK_FILENAME = "pr-review-record.lock"
_NO_TIME = datetime.min.replace(tzinfo=UTC)


class ReviewVerdict(StrEnum):
    """Outcome of one pull request review record."""

    CLEAN = "clean"
    DEFECTS = "defects"


class ReviewRecord(BaseModel):
    """The review record of one lens, read from a pull request comment (#9735)."""

    model_config = ConfigDict(frozen=True)

    head: str
    verdict: ReviewVerdict
    lens: Persona
    commands: tuple[str, ...] = ()
    author: str = ""
    comment_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    stale: bool = False


class ReviewRecordsSummary(BaseModel):
    """Current-head and stale review records read from a pull request (#9735)."""

    model_config = ConfigDict(frozen=True)

    pull_request: int
    repo: str
    head: str
    records: tuple[ReviewRecord, ...] = ()
    stale_records: tuple[ReviewRecord, ...] = ()
    clean_lenses: tuple[str, ...] = ()
    clean_lens_count: int = 0


def _record_payload(record: ReviewRecord) -> str:
    """Render the hidden structured line of one record."""
    data: dict[str, object] = {
        "head": record.head,
        "verdict": record.verdict.value,
        "lens": record.lens.value,
        "commands": list(record.commands),
    }
    if record.updated_at is not None:
        data["recorded_at"] = record.updated_at.isoformat()
    payload = json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return f"{CONST_PR_REVIEW_RECORD_DATA_PREFIX}{payload.replace('--', '\\u002d\\u002d')} -->"


def format_review_record_body(head: str, records: Sequence[ReviewRecord]) -> str:
    """Render the Markdown body of the one comment that holds the `records` of `head`, with one
    hidden structured line for each record (#9735, #11191)."""
    lines = ["### Review record", "", f"- **Head:** `{head}`"]
    for record in records:
        lines.append(f"- **Lens `{record.lens.value}`:** `{record.verdict.value}`")
        lines.extend(f"  - `{command}`" for command in record.commands)
    lines.append("")
    lines.extend(_record_payload(record) for record in records)
    return "\n".join(lines)


def _in_utc(moment: datetime) -> datetime:
    """`moment` in UTC. A time with no zone is UTC already."""
    return moment.astimezone(UTC) if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def _parse_payload(line: str) -> ReviewRecord | None:
    """Parse one hidden structured line, or return None."""
    if not (line.startswith(CONST_PR_REVIEW_RECORD_DATA_PREFIX) and line.endswith("-->")):
        return None
    try:
        data = json.loads(line[len(CONST_PR_REVIEW_RECORD_DATA_PREFIX) : -len("-->")])
    except ValueError, RecursionError:
        return None
    if not isinstance(data, dict):
        return None
    try:
        head = str(data["head"]).strip()
        verdict = ReviewVerdict(str(data["verdict"]))
        lens = Persona(str(data["lens"]))
        recorded_at = data.get("recorded_at")
        updated_at = datetime.fromisoformat(str(recorded_at)) if recorded_at else None
        if updated_at is not None:
            updated_at = _in_utc(updated_at)
    except KeyError, ValueError, OverflowError:
        return None
    listed = data.get("commands") or []
    if not head or not isinstance(listed, list):
        return None
    commands = tuple(c for c in listed if isinstance(c, str) and c.strip())
    return ReviewRecord(
        head=head, verdict=verdict, lens=lens, commands=commands, updated_at=updated_at
    )


def parse_review_records(
    body: str,
    *,
    author: str = "",
    comment_id: int | None = None,
    created_at: datetime | None = None,
    updated_at: datetime | None = None,
) -> tuple[ReviewRecord, ...]:
    """Parse each record of one `CommentJob.PR_REVIEW_RECORD` comment body.

    A record that a later one moved down holds the time of its own last write. The newest record
    holds none and takes `updated_at` of the comment.
    """
    spec = classify_comment_job(body)
    if spec is None or spec.job is not CommentJob.PR_REVIEW_RECORD:
        return ()
    parsed = (_parse_payload(raw.strip()) for raw in body.splitlines())
    return tuple(
        record.model_copy(
            update={
                "author": author,
                "comment_id": comment_id,
                "created_at": created_at,
                "updated_at": record.updated_at or updated_at,
            }
        )
        for record in parsed
        if record is not None
    )


def _merge_record(existing: IssueComment, record: ReviewRecord) -> str:
    """Return the body of `existing` with `record` in place of the record of the same lens.

    The newest record comes first and holds no time: the edit gives the comment its `updated_at`.
    The record that was first until now keeps the `updated_at` that the comment had. Thus GitHub
    sets each time, and no clock of a host does. A record changes no text only when it is already
    the newest record of the comment (#11197).
    """
    held = parse_review_records(existing.body)
    if held and (held[0].lens, held[0].verdict, held[0].commands) == (
        record.lens,
        record.verdict,
        record.commands,
    ):
        return format_review_record_body(record.head, held)
    timed = parse_review_records(existing.body, updated_at=existing.updated_at)
    others = [old for old in timed if old.lens is not record.lens]
    return format_review_record_body(record.head, [record, *others])


def record_last_write(record: ReviewRecord) -> datetime:
    """UTC last-write time of `record`, preferring `updated_at` over `created_at` (#9907)."""
    ts = record.updated_at or record.created_at
    return _NO_TIME if ts is None else _in_utc(ts)


def open_defect_lenses(summary: ReviewRecordsSummary | None, head: str) -> tuple[str, ...]:
    """The lenses that hold the draft `head` with an open `defects` review record.

    A lens is open when its latest record for `head` has the verdict `defects`. A record of another
    head or a stale record does not count, and a later `clean` record of the same lens removes the
    hold. Records of one lens at equal last-write time hold on `defects`.
    """
    if summary is None:
        return ()
    current = [record for record in summary.records if record.head == head and not record.stale]
    latest: dict[Persona, datetime] = {}
    for record in current:
        latest[record.lens] = max(latest.get(record.lens, _NO_TIME), record_last_write(record))
    open_lenses = {
        record.lens.value
        for record in current
        if record.verdict is ReviewVerdict.DEFECTS
        and record_last_write(record) == latest[record.lens]
    }
    return tuple(sorted(open_lenses))


def _latest_of_each_lens(records: Sequence[ReviewRecord]) -> list[ReviewRecord]:
    """Drop each record that a later record of the same login, lens and head replaces.

    One login can hold two comments for a head, for example when one of them has the older form
    with one comment for each lens. Records of equal time all stay, so a defect is not hidden.
    """
    latest: dict[tuple[str, Persona, str], datetime] = {}
    for record in records:
        key = (record.author, record.lens, record.head)
        latest[key] = max(latest.get(key, _NO_TIME), record.updated_at or _NO_TIME)
    return [
        record
        for record in records
        if (record.updated_at or _NO_TIME) == latest[record.author, record.lens, record.head]
    ]


@contextmanager
def _hold_record_lock() -> Iterator[None]:
    """Let the review record writers of this host take turns, so that no writer edits a comment
    from a text that another writer has changed since (#11191)."""
    cache_dir = Path(user_cache_dir(CONST_APP_NAME))
    cache_dir.mkdir(parents=True, exist_ok=True)
    with FileLock(cache_dir / _RECORD_LOCK_FILENAME, is_singleton=True):
        yield


def record_pr_review(
    repo: str,
    number: int,
    *,
    head: str,
    verdict: ReviewVerdict,
    lens: Persona,
    commands: Sequence[str] = (),
    client: GitHubClient | None = None,
    actor: str | None = None,
) -> bool:
    """Write the review of `lens` into the one record comment of `head` on pull request `number`.

    The comment keeps the records of the other lenses of the same head and login (#9735, #11191).
    """
    normalized_head = head.strip()
    if not normalized_head:
        raise ValidationError("Review record requires a non-empty --head SHA.")

    gh_client = client if client is not None else get_github_session().client
    pull = gh_client.get_pull(repo, number)
    if pull.head.sha != normalized_head:
        raise ValidationError(
            f"Pull request #{number} head is {pull.head.sha}, not {normalized_head}."
        )

    with _hold_record_lock():
        record = ReviewRecord(
            head=normalized_head,
            verdict=verdict,
            lens=lens,
            commands=tuple(cmd.strip() for cmd in commands if cmd.strip()),
        )
        comment = JobComment(
            job=CommentJob.PR_REVIEW_RECORD,
            kind=CommentKind.STATE,
            key=normalized_head,
            body=format_review_record_body(normalized_head, [record]),
            allow_repeat=True,
            merge=partial(_merge_record, record=record),
        )
        return post_client_job_comment(repo, number, comment, client=gh_client, actor=actor)


def read_pr_review_records(
    repo: str,
    number: int,
    *,
    client: GitHubClient | None = None,
    head: str | None = None,
) -> ReviewRecordsSummary:
    """Read review records on pull request `number`, separating current-head from stale (#9735).

    Only a comment of an account with write access or of the Service App's bot holds a record
    (`trusted_replies`): any account can comment on a public repository.
    """
    gh_client = client if client is not None else get_github_session().client
    current_head = head if head is not None else gh_client.get_pull(repo, number).head.sha
    comments = trusted_replies(gh_client.list_issue_comments(repo, number))

    current: list[ReviewRecord] = []
    stale: list[ReviewRecord] = []
    for comment in comments:
        for parsed in parse_review_records(
            comment.body,
            author=comment.author,
            comment_id=comment.id,
            created_at=comment.created_at,
            updated_at=comment.updated_at,
        ):
            if parsed.head == current_head:
                current.append(parsed)
            else:
                stale.append(parsed.model_copy(update={"stale": True}))

    current = _latest_of_each_lens(current)
    clean_lenses = tuple(
        sorted({rec.lens.value for rec in current if rec.verdict is ReviewVerdict.CLEAN})
    )
    return ReviewRecordsSummary(
        pull_request=number,
        repo=repo,
        head=current_head,
        records=tuple(current),
        stale_records=tuple(stale),
        clean_lenses=clean_lenses,
        clean_lens_count=len(clean_lenses),
    )


def plan_pr_review_record(number: int, *, repo: str | None = None) -> list[PlannedRequest]:
    """Return planned GitHub requests for `devops pr review-record` (#9735)."""
    target = repo or ":owner/:repo"
    return [
        PlannedRequest(method="GET", target=f"repos/{target}/pulls/{number}"),
        PlannedRequest(
            method="GET",
            target=f"repos/{target}/issues/{number}/comments",
            repeat="for each page",
        ),
        PlannedRequest(
            method="PATCH",
            target=f"repos/{target}/issues/comments/<comment-id>",
            stdin='{"body": "<review record comment>"}',
            condition=f"a comment of this identity holds {CONST_PR_REVIEW_RECORD_MARKER} for the same head, and its record of the lens changes",
        ),
        PlannedRequest(
            method="POST",
            target=f"repos/{target}/issues/{number}/comments",
            stdin='{"body": "<review record comment>"}',
            condition="no comment of this identity holds that head yet",
        ),
    ]


def plan_pr_review_records(number: int, *, repo: str | None = None) -> list[PlannedRequest]:
    """Return planned GitHub requests for `devops pr review-records` (#9735)."""
    target = repo or ":owner/:repo"
    return [
        PlannedRequest(method="GET", target=f"repos/{target}/pulls/{number}"),
        PlannedRequest(
            method="GET",
            target=f"repos/{target}/issues/{number}/comments",
            repeat="for each page",
        ),
    ]


__all__ = [
    "ReviewRecord",
    "ReviewRecordsSummary",
    "ReviewVerdict",
    "format_review_record_body",
    "open_defect_lenses",
    "parse_review_records",
    "plan_pr_review_record",
    "plan_pr_review_records",
    "read_pr_review_records",
    "record_last_write",
    "record_pr_review",
]
