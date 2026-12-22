"""Pull request head-bound review records written and read through the GitHub session (#9735)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from devops_cli.ai.personas import Persona
from devops_cli.config.constants import (
    CONST_PR_REVIEW_RECORD_DATA_PREFIX,
    CONST_PR_REVIEW_RECORD_MARKER,
)
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import ValidationError
from devops_cli.github.client import GitHubClient
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    JobComment,
    classify_comment_job,
)
from devops_cli.roadmap.stores.job_comments import post_client_job_comment


class ReviewVerdict(StrEnum):
    """Outcome of one pull request review record."""

    CLEAN = "clean"
    DEFECTS = "defects"


class ReviewRecord(BaseModel):
    """One parsed review record comment from a pull request (#9735)."""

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


def format_review_record_body(
    head: str,
    verdict: ReviewVerdict,
    lens: Persona,
    commands: Sequence[str] = (),
) -> str:
    """Render the Markdown body and hidden structured payload of one review record (#9735)."""
    cleaned_commands = [cmd.strip() for cmd in commands if cmd.strip()]
    payload = json.dumps(
        {
            "head": head,
            "verdict": verdict.value,
            "lens": lens.value,
            "commands": cleaned_commands,
        },
        sort_keys=True,
        ensure_ascii=True,
        separators=(",", ":"),
    ).replace("--", "\\u002d\\u002d")

    lines = [
        f"### Review record (`{lens.value}`)",
        "",
        f"- **Head:** `{head}`",
        f"- **Verdict:** `{verdict.value}`",
        f"- **Lens:** `{lens.value}`",
    ]
    if cleaned_commands:
        lines.append("- **Commands:**")
        for command in cleaned_commands:
            lines.append(f"  - `{command}`")
    else:
        lines.append("- **Commands:** none")
    lines.append("")
    lines.append(f"{CONST_PR_REVIEW_RECORD_DATA_PREFIX}{payload} -->")
    return "\n".join(lines)


def parse_review_record(
    body: str,
    *,
    author: str = "",
    comment_id: int | None = None,
    created_at: datetime | None = None,
    updated_at: datetime | None = None,
    stale: bool = False,
) -> ReviewRecord | None:
    """Parse one `CommentJob.PR_REVIEW_RECORD` comment body, or return None."""
    spec = classify_comment_job(body)
    if spec is None or spec.job is not CommentJob.PR_REVIEW_RECORD:
        return None
    for raw in body.splitlines():
        stripped = raw.strip()
        if not (
            stripped.startswith(CONST_PR_REVIEW_RECORD_DATA_PREFIX) and stripped.endswith("-->")
        ):
            continue
        raw_json = stripped[len(CONST_PR_REVIEW_RECORD_DATA_PREFIX) : -len("-->")].strip()
        try:
            data = json.loads(raw_json)
        except json.JSONDecodeError:
            return None
        if not isinstance(data, dict):
            return None
        try:
            head = str(data["head"]).strip()
            verdict = ReviewVerdict(str(data["verdict"]))
            lens = Persona(str(data["lens"]))
            raw_commands = data.get("commands") or []
            commands = tuple(str(c) for c in raw_commands if isinstance(c, str) and c.strip())
        except KeyError, ValueError:
            return None
        if not head:
            return None
        return ReviewRecord(
            head=head,
            verdict=verdict,
            lens=lens,
            commands=commands,
            author=author,
            comment_id=comment_id,
            created_at=created_at,
            updated_at=updated_at,
            stale=stale,
        )
    return None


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
    """Write or update one head-bound review record comment on pull request `number` (#9735)."""
    normalized_head = head.strip()
    if not normalized_head:
        raise ValidationError("Review record requires a non-empty --head SHA.")

    gh_client = client if client is not None else get_github_session().client
    pull = gh_client.get_pull(repo, number)
    if pull.head.sha != normalized_head:
        raise ValidationError(
            f"Pull request #{number} head is {pull.head.sha}, not {normalized_head}."
        )

    comment = JobComment(
        job=CommentJob.PR_REVIEW_RECORD,
        kind=CommentKind.STATE,
        key=f"{normalized_head}:{lens.value}",
        body=format_review_record_body(normalized_head, verdict, lens, commands),
        allow_repeat=True,
    )
    return post_client_job_comment(
        repo,
        number,
        comment,
        client=gh_client,
        actor=actor,
    )


def read_pr_review_records(
    repo: str,
    number: int,
    *,
    client: GitHubClient | None = None,
    head: str | None = None,
) -> ReviewRecordsSummary:
    """Read review records on pull request `number`, separating current-head from stale (#9735)."""
    gh_client = client if client is not None else get_github_session().client
    current_head = head if head is not None else gh_client.get_pull(repo, number).head.sha
    comments = gh_client.list_issue_comments(repo, number)

    current: list[ReviewRecord] = []
    stale: list[ReviewRecord] = []
    for comment in comments:
        parsed = parse_review_record(
            comment.body,
            author=comment.author,
            comment_id=comment.id,
            created_at=comment.created_at,
            updated_at=comment.updated_at,
        )
        if parsed is None:
            continue
        if parsed.head == current_head:
            current.append(parsed)
        else:
            stale.append(parsed.model_copy(update={"stale": True}))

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
            condition=f"a comment of this identity holds {CONST_PR_REVIEW_RECORD_MARKER} for the same head and lens",
        ),
        PlannedRequest(
            method="POST",
            target=f"repos/{target}/issues/{number}/comments",
            stdin='{"body": "<review record comment>"}',
            condition="no comment of this identity holds that head and lens yet",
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
    "parse_review_record",
    "plan_pr_review_record",
    "plan_pr_review_records",
    "read_pr_review_records",
    "record_pr_review",
]
