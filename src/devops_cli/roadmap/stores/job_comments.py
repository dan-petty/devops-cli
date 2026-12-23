"""Central job-comment writer shared by `RoadmapStore` and PR/GitHub client callers (#6200)."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime
from typing import TYPE_CHECKING, Any, Protocol

from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.git import GitHubNotFoundError, GitHubOperationError
from devops_cli.github.client import IssueComment as ClientIssueComment
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.stores.comment_registry import (
    COMMENT_REGISTRY,
    CommentJob,
    CommentKind,
    CommentSpec,
    JobComment,
    format_key_line,
    parse_key_line,
    sorted_facts_hash,
)
from devops_cli.roadmap.stores.comment_repeat import refused_repeat

if TYPE_CHECKING:
    from devops_cli.github.client import GitHubClient


class PostedResult(Protocol):
    """Minimal return value matching `PostedComment`."""

    @property
    def url(self) -> str | None: ...

    @property
    def posted(self) -> bool: ...


def _event_facts_hash(comment: JobComment) -> str:
    if comment.facts:
        return sorted_facts_hash(comment.facts)
    return hashlib.sha256(comment.body.encode("utf-8")).hexdigest()


def _starts_with_job_marker(body: str, spec: CommentSpec) -> bool:
    first = ""
    for raw in body.splitlines():
        stripped = raw.strip()
        if stripped:
            first = stripped
            break
    if not first:
        return False
    if first == spec.marker:
        return True
    return any(
        first.startswith(prefix) and first.endswith("-->") for prefix in spec.legacy_prefixes
    )


def format_job_comment(comment: JobComment, *, facts_hash: str | None = None) -> str:
    """Format `comment` with its registered opening marker and trailing hidden key line without truncating text."""
    spec = COMMENT_REGISTRY[comment.job]
    text = comment.body.rstrip("\n")
    if not _starts_with_job_marker(text, spec):
        text = f"{spec.marker}\n{text}" if text else spec.marker
    key_line = format_key_line(comment.job, comment.kind, comment.key, facts_hash=facts_hash)
    return f"{text}\n{key_line}"


def _body_without_trailing_key(body: str) -> str:
    lines = body.rstrip("\n").splitlines()
    if lines and parse_key_line(lines[-1]) is not None:
        return "\n".join(lines[:-1])
    return body.rstrip("\n")


def _matches_legacy_state(existing_body: str, spec: CommentSpec, key: str) -> bool:
    if not _starts_with_job_marker(existing_body, spec):
        return False
    if not key or key == spec.job.value:
        return True
    return any(line.strip() == key or key in line for line in existing_body.splitlines()[:4])


def _find_state_comment(
    comments: Sequence[Any],
    spec: CommentSpec,
    key: str,
    *,
    actor: str | None,
) -> Any | None:
    for comment in comments:
        author = getattr(comment, "author_login", None) or getattr(comment, "author", None) or ""
        if actor and author != actor:
            continue
        body = getattr(comment, "body", "")
        parsed = parse_key_line(body)
        if parsed is not None:
            if parsed.job is spec.job and parsed.kind is CommentKind.STATE and parsed.key == key:
                return comment
        elif _matches_legacy_state(body, spec, key):
            return comment
    return None


def _merged_into(existing: Any | None, comment: JobComment) -> JobComment:
    """Return `comment` with the body that its `merge` makes from `existing`."""
    if existing is None or comment.merge is None:
        return comment
    return replace(comment, body=comment.merge(existing))


def _last_event_hash(
    comments: Sequence[Any], job: CommentJob, key: str
) -> tuple[Any, str | None] | None:
    for comment in reversed(comments):
        body = getattr(comment, "body", "")
        parsed = parse_key_line(body)
        if parsed is not None and parsed.job is job and parsed.kind is CommentKind.EVENT:
            if parsed.key == key:
                return comment, parsed.facts_hash
    return None


def write_job_comment(
    target_number: int,
    comment: JobComment,
    *,
    list_comments: Callable[[], Sequence[Any]],
    create_comment: Callable[[str], str | None],
    edit_comment: Callable[[int, str], None],
    actor: str | None,
    now: datetime,
    make_result: Callable[[str | None, bool], Any],
) -> Any:
    """Execute one STATE or EVENT job comment write through the supplied storage callbacks."""
    spec = COMMENT_REGISTRY[comment.job]
    existing_comments = list(list_comments())

    if comment.kind is CommentKind.STATE:
        existing = _find_state_comment(existing_comments, spec, comment.key, actor=actor)
        rendered = format_job_comment(_merged_into(existing, comment))
        if existing is not None:
            existing_body = getattr(existing, "body", "")
            existing_url = existing.url
            if _body_without_trailing_key(existing_body) == _body_without_trailing_key(rendered):
                return make_result(existing_url, False)
            cid = getattr(existing, "id", None)
            if cid is None:
                raise GitHubOperationError(
                    f"A marked comment on #{target_number} holds no id, so it cannot be edited.",
                    operation="roadmap.issue.edit_comment",
                )
            edit_comment(int(cid), rendered)
            return make_result(existing_url, True)
        if not comment.allow_repeat:
            earlier = refused_repeat(target_number, rendered, lambda: existing_comments, now=now)
            if earlier is not None:
                return make_result(earlier.url, False)
        return make_result(create_comment(rendered), True)

    facts_hash = _event_facts_hash(comment)
    last_event = _last_event_hash(existing_comments, comment.job, comment.key)
    if not comment.allow_repeat and last_event is not None and last_event[1] == facts_hash:
        return make_result(last_event[0].url, False)

    rendered = format_job_comment(comment, facts_hash=facts_hash)
    if not comment.allow_repeat:
        earlier = refused_repeat(target_number, rendered, lambda: existing_comments, now=now)
        if earlier is not None:
            return make_result(earlier.url, False)
    return make_result(create_comment(rendered), True)


def _resolve_client_actor(client: GitHubClient | None, actor: str | None) -> str:
    if actor is not None:
        return actor
    session = getattr(client, "_session", None) if client is not None else None
    if client is not None and session is None:
        return ""
    try:
        source = session if session is not None else get_github_session()
        return str(getattr(source, "login", "") or "")
    except DevOpsCLIError, RuntimeError, AttributeError:
        return ""


def post_client_job_comment(
    repo: str,
    number: int,
    comment: JobComment,
    *,
    client: GitHubClient | None = None,
    actor: str | None = None,
    now: datetime | None = None,
) -> bool:
    """Write `comment` on issue or pull request `number` of `repo` via `GitHubClient` (#6200)."""
    from datetime import UTC

    gh_client = client if client is not None else get_github_session().client
    resolved_actor = _resolve_client_actor(client, actor)

    def list_fn() -> Sequence[ClientIssueComment]:
        try:
            return gh_client.list_issue_comments(repo, number)
        except GitHubNotFoundError:
            return []

    def create_fn(rendered: str) -> str | None:
        gh_client.create_issue_comment(repo, number, rendered)
        return None

    def edit_fn(cid: int, rendered: str) -> None:
        gh_client.update_issue_comment(repo, cid, rendered)

    def make_result(_url: str | None, posted: bool) -> bool:
        return posted

    return bool(
        write_job_comment(
            number,
            comment,
            list_comments=list_fn,
            create_comment=create_fn,
            edit_comment=edit_fn,
            actor=resolved_actor or None,
            now=now or datetime.now(UTC),
            make_result=make_result,
        )
    )


__all__ = [
    "format_job_comment",
    "post_client_job_comment",
    "write_job_comment",
]
