"""The GitHub roadmap store: milestones, Items and their labels read and written through `gh`,
and REST listings read through the GitHub session (ADR 0042).

Every gh command goes through an injected runner that defaults to `run_gh`. The REST listings
(milestones, issues, issue events and comments) are read through the session the store is
given, else the process's, with its `paginate()` (#983): it follows GitHub's `Link: rel="next"`,
raises on a page that holds no list and on a listing past its page cap, so a listing never ends
short without saying so, and it requests a page only when the store reads on into it. A
milestone is a planning bucket with any title: the store reads every milestone, identifies it by
its number and orders the milestones by due date, then by number. No title is read as a version.

The store reads the listing of every issue, open and closed, once for its life, one command or
one Service round (#1361): `items()`, `issues()` and `candidates()` share it, and the store's own
writes keep it current with the issues GitHub returns. A milestone's items and the backlog are
read as their own listings. A poll reads the repository's issue events newest first and stops at
the first event older than the time it reads from, requesting no later page (#1360). The newest
commit that changed a path is one `gh api` read of the commits listing, one commit a page, which
the store makes once for each path (#2005).

A field or mark write reads the issue first (`GET`), so the job record it writes joins the one
the issue holds then and a field a person changed since the store read it raises
`RoadmapItemChangedError` before any write. It then sends one `PATCH` of the issue with its
labels and its body, which holds the record block: GitHub takes both in one request, so the
field and its record never disagree. A write of a new body for an Item raises the same error when
the text that the issue holds then is not the text of the Item: the caller made the new body from
that text, and another writer can add a block to the issue in the time between (#11968). GitHub
has no conditional write of an issue, so after each
body `PATCH` the store reads GraphQL `userContentEdits` to detect a body edit by another actor
between its `GET` and `PATCH`; when one is found, it increments `ROADMAP_RECORD_LOST_EDIT_TOTAL`,
writes its record change once more on the body of that edit (or raises `RoadmapEditLostError`
on a `text=` write or a second loss in one write) (#9783). Within one process, `_JOB_RECORD_LOCK`
holds each write from its read to its `PATCH`, so threads that open a store each
never write back a record that another thread changed since it was read (#1532). The only GraphQL
reads are an issue's closes, reopens, renames, `userContentEdits`, and the repository's
visibility; no request reaches a project board.

A read of an issue by its number can answer with another issue: GitHub redirects the read of an
issue that was transferred to another repository, and the answer then holds the number and the
repository of the issue at its new place. So the store compares the number and the repository of
each such answer with the request (`_answered`, #7331). An answer that names another issue is no
issue of this repository, as a missing one: a read gives None, a write raises before any request,
and the listing of the store, its snapshot and the brain drop the record of the number.

A read of one issue by its number that answers 301 or 410 says the same with no payload, and so
does a 404 of a listing below a number whose issue read then gives no issue. Each call that raises
for a number that is no issue of the repository raises `GitHubNotAnIssueError`, so a row leaves
that one item out and goes on with its other items (#7337).
"""

from __future__ import annotations

import json
import logging
import subprocess
import threading
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from http import HTTPStatus
from itertools import islice
from pathlib import Path, PurePosixPath
from typing import Any, Final, Protocol, cast, runtime_checkable
from urllib.parse import quote, urlencode, urlsplit

from pydantic import AliasPath, BaseModel, Field, TypeAdapter
from pydantic import ValidationError as MalformedPayloadError

from devops_cli.config.constants import (
    CONST_GH_ISSUE_EVENT_CHANGE_KINDS,
    CONST_GH_RAW_CONTENT_ACCEPT,
    CONST_GIT_CLI,
)
from devops_cli.config.defaults import (
    DEFAULT_GH_ISSUE_TIMELINE_LIMIT,
    DEFAULT_GH_REST_PER_PAGE,
)
from devops_cli.exceptions.git import (
    GitHubFileNotFoundError,
    GitHubNotAnIssueError,
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubScopeError,
    GitHubUnauthenticatedError,
    GitHubUnreadError,
)
from devops_cli.exceptions.roadmap import (
    RoadmapEditLostError,
    RoadmapRecordMarkLostError,
)
from devops_cli.github.check_verdict import read_check_runs
from devops_cli.github.client import search_issue_hits
from devops_cli.github.error_classifier import (
    classify_gh_failure,
    gh_http_status,
    is_gh_refused_by_token,
    is_gh_unread,
)
from devops_cli.github.issue_answer import (
    NO_ISSUE_STATUSES,
    CurrentName,
    answered_repository,
    answers_request,
    page_repository,
    says_no_issue,
)
from devops_cli.github.rate_limiter import (
    GRAPHQL_RATE_LIMIT_SELECTION,
    parse_gh_include_output,
    pre_admitted_requests,
    run_gh,
)
from devops_cli.github.repo_ref import RepoRef, is_repository_name
from devops_cli.github.request_scope import request_labels
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.record_lock import RecordLockGuard, acquire_record_lock
from devops_cli.roadmap.stores.brain_issues import (
    CachedIssue,
    CachedPullRequest,
    PullRequestRecord,
    cached_issue,
    cached_pull_request,
    forget_issue,
    remember_issue,
    remember_pull_request,
)
from devops_cli.roadmap.stores.comment_repeat import refused_repeat
from devops_cli.roadmap.stores.job_comments import write_job_comment
from devops_cli.roadmap.stores.listing_snapshot import FULL_LISTING, ListingRead
from devops_cli.roadmap.stores.store import (
    BranchHead,
    Candidate,
    Change,
    ChangeKind,
    ClosedPull,
    CloseReason,
    Closure,
    CodeSearchHit,
    CommentTarget,
    Evidence,
    EvidenceKind,
    GitHubState,
    ImplementRecordKey,
    IssueComment,
    IssueRecord,
    Item,
    ItemField,
    JobComment,
    Milestone,
    OpenPull,
    PostedComment,
    ReferenceFacts,
    RepositoryFacts,
    RepositoryLabel,
    RoadmapStore,
    TitleRename,
    already_closed,
    as_utc,
    closed_body,
    decode_job_record,
    find_milestone,
    is_fixed_since,
    item_of,
    milestone_edits,
    milestone_order,
    record_block,
    relabeled,
    require_milestone,
    require_same_body,
    require_unchanged,
    require_value,
    select_candidates,
    select_items,
    split_record,
    with_record,
    written_elsewhere,
)
from devops_cli.telemetry.instruments import (
    BRAIN_CACHE_TOTAL,
    ROADMAP_RECORD_LOST_EDIT_TOTAL,
    ROADMAP_RECORD_REPAIRS_TOTAL,
    emit,
)
from devops_cli.valkey.client import ValkeyClient

logger = logging.getLogger(__name__)

_JOB_RECORD_LOCK = threading.Lock()
"""Held from the read of an issue to the write of its job record, across every store in the
process: threads can each open a store, and mark the same Items (#1532)."""


class GhRunner(Protocol):
    """Runs one `gh` command the way `run_gh` does, returning the finished process."""

    def __call__(
        self,
        args: list[str],
        *,
        input: str | None = ...,
        check: bool = ...,
        quiet: bool = ...,
    ) -> subprocess.CompletedProcess[str]: ...


class ListingSession(Protocol):
    """Reads a REST listing page by page, as `GitHubSession.paginate` does (#983)."""

    def paginate(self, path: str, *, iterable_key: str | None = ...) -> Iterator[Any]: ...


@runtime_checkable
class SearchSession(Protocol):
    """Sends one REST request and gives its answer, as `GitHubSession.rest` does. A search of
    the reference step is one request of one page (#4672)."""

    def rest(self, method: str, path: str, *, accept: str | None = ..., body: Any = ...) -> Any: ...


# ── Payloads gh returns ───────────────────────────────────────────────────────


class _NamedPayload(BaseModel):
    name: str


class _MilestonePayload(BaseModel):
    number: int
    title: str
    description: str | None = None
    state: GitHubState
    open_issues: int = 0
    closed_issues: int = 0
    due_on: datetime | None = None
    closed_at: datetime | None = None

    def milestone(self) -> Milestone:
        return Milestone(
            number=self.number,
            title=self.title,
            description=self.description or "",
            state=self.state,
            due_on=self.due_on.date() if self.due_on else None,
            open_issues=self.open_issues,
            closed_issues=self.closed_issues,
            closed_at=self.closed_at,
        )


class _IssuePayload(BaseModel):
    id: int = 0
    number: int
    title: str
    url: str | None = None
    html_url: str
    body: str | None = None
    state: GitHubState
    state_reason: str | None = None
    labels: list[_NamedPayload] = Field(default_factory=list)
    milestone: str | None = Field(default=None, validation_alias=AliasPath("milestone", "title"))
    pull_request: dict[str, Any] | None = None
    draft: bool = False
    author_association: str | None = None
    author_login: str | None = Field(default=None, validation_alias=AliasPath("user", "login"))
    created_at: datetime | None = None
    updated_at: datetime | None = None
    closed_at: datetime | None = None
    comments: int = 0
    sub_issues: int = Field(default=0, validation_alias=AliasPath("sub_issues_summary", "total"))
    sub_issues_completed: int = Field(
        default=0, validation_alias=AliasPath("sub_issues_summary", "completed")
    )
    blocked_by: int = Field(
        default=0, validation_alias=AliasPath("issue_dependencies_summary", "total_blocked_by")
    )
    repository_url: str | None = None
    parent_issue_url: str | None = None

    @property
    def parent(self) -> int | None:
        """The number of the parent when it is an issue of this issue's repository: the parent's
        URL is the repository's URL, then `/issues/<number>`. A parent in another repository
        names another issue, whatever its number."""
        if self.parent_issue_url is None or self.repository_url is None:
            return None
        number = self.parent_issue_url.removeprefix(f"{self.repository_url}/issues/")
        return int(number) if number.isdecimal() else None

    @property
    def repository(self) -> RepoRef | None:
        """The repository that the answer names: the one of `repository_url`, else the one of
        `url`, else the one of the page `html_url`. None when no field names a repository."""
        return answered_repository(
            repository_url=self.repository_url, url=self.url, html_url=self.html_url
        )

    @property
    def label_names(self) -> tuple[str, ...]:
        return tuple(label.name for label in self.labels)

    @property
    def merged_at(self) -> datetime | None:
        """When a pull request merged, or None for an issue and an unmerged pull request."""
        found = (self.pull_request or {}).get("merged_at")
        return datetime.fromisoformat(found) if isinstance(found, str) else None

    def split(self) -> tuple[str, dict[str, Any]]:
        """The body with its record block taken out, and the JSON object the block holds."""
        return split_record(self.body or "", issue=f"#{self.number}")

    def record(self) -> IssueRecord:
        """The issue as a record. The block of the body is read as the record of this issue: a
        block that was written for another issue gives an empty job record and `foreign_record`
        (#7347)."""
        body, held = self.split()
        return IssueRecord(
            id=self.id,
            number=self.number,
            title=self.title,
            url=self.html_url,
            body=body,
            state=self.state,
            state_reason=self.state_reason,
            labels=self.label_names,
            milestone=self.milestone,
            pull_request=self.pull_request is not None,
            author_association=self.author_association,
            author_login=self.author_login,
            created_at=self.created_at,
            updated_at=self.updated_at,
            closed_at=self.closed_at,
            merged_at=self.merged_at,
            comments=self.comments,
            sub_issues=self.sub_issues,
            sub_issues_completed=self.sub_issues_completed,
            parent=self.parent,
            blocked_by=self.blocked_by,
            job_record=decode_job_record(held, issue=f"#{self.number}", number=self.number),
            foreign_record=written_elsewhere(held, number=self.number),
        )


class _BlockerPayload(BaseModel):
    """One issue of the listing of the issues that block an issue: its number, and the
    repository it belongs to."""

    number: int
    repository_url: str | None = None


class _PullPayload(BaseModel):
    number: int
    title: str
    html_url: str
    draft: bool = False
    head_ref: str = Field(validation_alias=AliasPath("head", "ref"))
    head_sha: str = Field(default="", validation_alias=AliasPath("head", "sha"))
    updated_at: datetime

    def pull(self) -> OpenPull:
        return OpenPull(
            number=self.number,
            title=self.title,
            url=self.html_url,
            head_ref=self.head_ref,
            head_sha=self.head_sha,
            draft=self.draft,
            updated_at=self.updated_at,
        )


class _ClosedPullPayload(BaseModel):
    number: int
    head_ref: str = Field(validation_alias=AliasPath("head", "ref"))
    head_sha: str = Field(default="", validation_alias=AliasPath("head", "sha"))
    closed_at: datetime | None = None
    merged_at: datetime | None = None

    def closed_pull(self) -> ClosedPull:
        return ClosedPull(
            number=self.number,
            head_ref=self.head_ref,
            head_sha=self.head_sha,
            closed_at=self.closed_at,
            merged_at=self.merged_at,
        )


class _LabelPayload(BaseModel):
    name: str
    color: str = ""
    description: str | None = None

    def label(self) -> RepositoryLabel:
        return RepositoryLabel(name=self.name, color=self.color, description=self.description or "")


class _EventPayload(BaseModel):
    event: str
    created_at: datetime
    number: int | None = Field(default=None, validation_alias=AliasPath("issue", "number"))
    pull_request: dict[str, Any] | None = Field(
        default=None, validation_alias=AliasPath("issue", "pull_request")
    )
    actor: str | None = Field(default=None, validation_alias=AliasPath("actor", "login"))
    label: str | None = Field(default=None, validation_alias=AliasPath("label", "name"))

    def change(self) -> Change | None:
        """The issue change this event reports, or None for pull requests and other events."""
        kind = CONST_GH_ISSUE_EVENT_CHANGE_KINDS.get(self.event)
        if kind is None or self.number is None or self.pull_request is not None:
            return None
        return Change(
            kind=ChangeKind(kind),
            number=self.number,
            actor=self.actor,
            at=self.created_at,
            label=self.label,
        )


class _IssueEventPayload(BaseModel):
    """An event of one issue's own listing (#2919). GitHub leaves the `issue` key out of that
    listing, so the number comes from the path the event was listed on, not from the event."""

    event: str
    created_at: datetime
    actor: str | None = Field(default=None, validation_alias=AliasPath("actor", "login"))
    label: str | None = Field(default=None, validation_alias=AliasPath("label", "name"))

    def change(self, number: int) -> Change | None:
        """The label change this event reports on issue `number`, or None for any other event."""
        kind = CONST_GH_ISSUE_EVENT_CHANGE_KINDS.get(self.event)
        if kind not in (ChangeKind.LABELED.value, ChangeKind.UNLABELED.value):
            return None
        return Change(
            kind=ChangeKind(kind),
            number=number,
            actor=self.actor,
            at=self.created_at,
            label=self.label,
        )


class _DirectoryEntryPayload(BaseModel):
    """One entry of the contents answer for a directory: the path and the kind of the entry."""

    path: str
    type: str


class _TreeEntryPayload(BaseModel):
    """One entry of the GraphQL answer for a directory. `text` is None for a binary file, and
    `truncated` says that it is not the whole text."""

    path: str
    type: str
    text: str | None = Field(default=None, validation_alias=AliasPath("object", "text"))
    truncated: bool = Field(default=False, validation_alias=AliasPath("object", "isTruncated"))


class _TreePayload(BaseModel):
    entries: list[_TreeEntryPayload]


class _FileTextsPayload(BaseModel):
    """The GraphQL answer for the files of a directory: None when it is not there."""

    tree: _TreePayload | None = Field(validation_alias=AliasPath("data", "repository", "object"))


class _IsPrivatePayload(BaseModel):
    is_private: bool = Field(validation_alias=AliasPath("data", "repository", "isPrivate"))


def _is_pull_request_url(url: str) -> bool:
    """Whether `url`, the page of a comment, is on a pull request. GitHub gives
    `https://github.com/<owner>/<repo>/pull/<number>#issuecomment-<id>` for such a comment and
    `.../issues/<number>#issuecomment-<id>` for a comment on an issue. The `issue_url` field names
    `issues/<number>` for both, so only this field tells them apart (#2754)."""
    return PurePosixPath(urlsplit(url).path).parts[3:4] == ("pull",)


class _CommentPayload(BaseModel):
    id: int | None = None
    body: str = ""
    created_at: datetime
    updated_at: datetime | None = None
    author_association: str | None = None
    author_login: str | None = Field(default=None, validation_alias=AliasPath("user", "login"))
    html_url: str = ""

    def comment(self) -> IssueComment:
        return IssueComment(
            body=self.body,
            created_at=self.created_at,
            id=self.id,
            author_association=self.author_association,
            author_login=self.author_login,
            on_pull_request=_is_pull_request_url(self.html_url),
            url=self.html_url or None,
            updated_at=self.updated_at,
        )


class _PostedCommentPayload(BaseModel):
    """The answer of GitHub to the post of a comment: the comment, of which the store reads only
    its page."""

    html_url: str = ""


@dataclass(frozen=True)
class _Posted:
    """What the store says of a comment that it was asked to post (`PostedComment`)."""

    url: str | None
    posted: bool

    def __bool__(self) -> bool:
        return self.posted


class _TimelineNodePayload(BaseModel):
    """A `ClosedEvent`, `ReopenedEvent` or `RenamedTitleEvent` as the timeline queries select it."""

    typename: str = Field(alias="__typename")
    created_at: datetime = Field(alias="createdAt")
    actor_type: str | None = Field(default=None, validation_alias=AliasPath("actor", "__typename"))
    state_reason: str | None = Field(default=None, alias="stateReason")
    duplicate_of: int | None = Field(
        default=None, validation_alias=AliasPath("duplicateOf", "number")
    )

    def closure(self) -> Closure:
        closed = self.typename == "ClosedEvent"
        return Closure(
            kind=ChangeKind.CLOSED if closed else ChangeKind.REOPENED,
            at=self.created_at,
            reason=self.state_reason.lower() if self.state_reason else None,
            duplicate_of=self.duplicate_of,
        )


class _BodyEditPayload(BaseModel):
    """One body edit from GraphQL `userContentEdits(first: 3)` (#9783)."""

    edited_at: datetime = Field(alias="editedAt")
    diff: str | None = None
    editor_login: str | None = Field(default=None, validation_alias=AliasPath("editor", "login"))


class _BodyEditsPayload(BaseModel):
    nodes: list[_BodyEditPayload | None] = Field(
        validation_alias=AliasPath("data", "repository", "issue", "userContentEdits", "nodes")
    )


class _TimelinePayload(BaseModel):
    nodes: list[_TimelineNodePayload] = Field(
        validation_alias=AliasPath("data", "repository", "issue", "timelineItems", "nodes")
    )
    total_count: int = Field(
        validation_alias=AliasPath("data", "repository", "issue", "timelineItems", "totalCount")
    )


class _WorkflowRunPayload(BaseModel):
    conclusion: str | None = None


class _CommitPayload(BaseModel):
    """A commit as the commits listing gives it: when its committer made it."""

    committed_at: datetime = Field(validation_alias=AliasPath("commit", "committer", "date"))


class _RepositoryPayload(BaseModel):
    """A repository as `repos/<owner>/<name>` gives it, with the keys `RepositoryFacts` keeps."""

    full_name: str
    html_url: str
    license: str | None = Field(default=None, validation_alias=AliasPath("license", "spdx_id"))
    archived: bool = False
    pushed_at: datetime | None = None
    stargazers_count: int = 0


class _ReleasePayload(BaseModel):
    """A release as `releases/latest` gives it."""

    tag_name: str
    published_at: datetime | None = None


class _CodeHitPayload(BaseModel):
    """One file of the answer of `search/code`: its path and the name of its repository."""

    path: str
    repository: str = Field(validation_alias=AliasPath("repository", "full_name"))
    private: bool = Field(validation_alias=AliasPath("repository", "private"))


class _FoundRepositoryPayload(BaseModel):
    """One repository of the answer of `search/repositories`, with the keys `ReferenceFacts`
    keeps."""

    full_name: str
    html_url: str
    private: bool
    description: str | None = None
    license: str | None = Field(default=None, validation_alias=AliasPath("license", "spdx_id"))
    archived: bool = False
    fork: bool = False
    pushed_at: datetime | None = None
    stargazers_count: int = 0

    def facts(self) -> ReferenceFacts:
        return ReferenceFacts(
            full_name=self.full_name,
            url=self.html_url,
            private=self.private,
            description=self.description or "",
            license=self.license,
            archived=self.archived,
            fork=self.fork,
            pushed_at=self.pushed_at,
            stars=self.stargazers_count,
        )


class _ReferenceRepositoryPayload(BaseModel):
    """A repository as the GraphQL read of the reference step gives it (#4672). `tests` and
    `test` are the objects at `HEAD:tests` and `HEAD:test`, None when the head has no such
    path."""

    full_name: str = Field(validation_alias="nameWithOwner")
    url: str
    private: bool = Field(validation_alias="isPrivate")
    description: str | None = None
    archived: bool = Field(default=False, validation_alias="isArchived")
    fork: bool = Field(default=False, validation_alias="isFork")
    pushed_at: datetime | None = Field(default=None, validation_alias="pushedAt")
    stars: int = Field(default=0, validation_alias="stargazerCount")
    license: str | None = Field(default=None, validation_alias=AliasPath("licenseInfo", "spdxId"))
    head_sha: str | None = Field(
        default=None, validation_alias=AliasPath("defaultBranchRef", "target", "oid")
    )
    tests: dict[str, Any] | None = None
    test: dict[str, Any] | None = None

    def facts(self) -> ReferenceFacts:
        return ReferenceFacts(
            full_name=self.full_name,
            url=self.url,
            private=self.private,
            description=self.description or "",
            license=self.license,
            archived=self.archived,
            fork=self.fork,
            pushed_at=self.pushed_at,
            stars=self.stars,
            head_sha=self.head_sha,
            has_tests=self.tests is not None or self.test is not None,
        )


class _ReferenceFactsPayload(BaseModel):
    repository: _ReferenceRepositoryPayload | None = Field(
        validation_alias=AliasPath("data", "repository")
    )


class _ExternalRefPayload(BaseModel):
    reference_type: str = Field(validation_alias="referenceType")
    reference_locator: str = Field(validation_alias="referenceLocator")


class _SbomPackagePayload(BaseModel):
    external_refs: list[_ExternalRefPayload] = Field(
        default_factory=list, validation_alias="externalRefs"
    )


class _SbomPayload(BaseModel):
    """The SPDX SBOM as `dependency-graph/sbom` gives it, with the package URLs of its packages."""

    packages: list[_SbomPackagePayload] = Field(validation_alias=AliasPath("sbom", "packages"))


class _BranchCommitPayload(BaseModel):
    sha: str = ""


class _BranchPayload(BaseModel):
    name: str
    commit: _BranchCommitPayload = Field(default_factory=_BranchCommitPayload)


class _CommitDetailPayload(BaseModel):
    committed_at: datetime | None = Field(
        default=None, validation_alias=AliasPath("commit", "committer", "date")
    )


_MILESTONE = TypeAdapter(_MilestonePayload)
_ISSUE = TypeAdapter(_IssuePayload)
_PULL = TypeAdapter(_PullPayload)
_CLOSED_PULL = TypeAdapter(_ClosedPullPayload)
_BRANCH = TypeAdapter(_BranchPayload)
_COMMIT_DETAIL = TypeAdapter(_CommitDetailPayload)
_LABEL = TypeAdapter(_LabelPayload)
_EVENT = TypeAdapter(_EventPayload)
_ISSUE_EVENT = TypeAdapter(_IssueEventPayload)
_BLOCKER = TypeAdapter(_BlockerPayload)
_DIRECTORY = TypeAdapter(list[_DirectoryEntryPayload])
_FILE_TEXTS = TypeAdapter(_FileTextsPayload)
_IS_PRIVATE = TypeAdapter(_IsPrivatePayload)
_REPOSITORY_PAYLOAD = TypeAdapter(_RepositoryPayload)


class _RepositoryName(BaseModel):
    """The name that `repos/<owner>/<name>` gives for the repository now."""

    full_name: str


_REPOSITORY_NAME = TypeAdapter(_RepositoryName)
# The statuses of a read of one issue number that say that the number was an issue of the
# repository: GitHub redirects a transferred issue and answers 410 for a deleted one.
_WAS_AN_ISSUE: Final = (HTTPStatus.MOVED_PERMANENTLY, HTTPStatus.GONE)
_RELEASE = TypeAdapter(_ReleasePayload)
_SBOM = TypeAdapter(_SbomPayload)
_CODE_HIT = TypeAdapter(_CodeHitPayload)
_FOUND_REPOSITORY = TypeAdapter(_FoundRepositoryPayload)
_REFERENCE_FACTS = TypeAdapter(_ReferenceFactsPayload)
# The key of the answer of a search that holds its results.
_SEARCH_ITEMS = "items"
# The SPDX reference type of a package URL.
_PURL_REFERENCE = "purl"


class _PullFilePayload(BaseModel):
    filename: str


_COMMENT = TypeAdapter(_CommentPayload)
_PULL_FILE = TypeAdapter(_PullFilePayload)
_POSTED_COMMENT = TypeAdapter(_PostedCommentPayload)
_BODY_EDITS = TypeAdapter(_BodyEditsPayload)
_TIMELINE = TypeAdapter(_TimelinePayload)
_WORKFLOW_RUN = TypeAdapter(_WorkflowRunPayload)
_COMMITS = TypeAdapter(list[_CommitPayload])
_ANY_OBJECT = TypeAdapter(dict[str, Any])

# The issue listing newest first, by the time each issue or pull request opened, and the entries
# of the one page that the newest issue is read from (#4540). A pull request takes a place on the
# page, so the newest issue stays on it while fewer than ten pull requests opened after it.
_NEWEST_ISSUES_QUERY = "state=all&sort=created&direction=desc"
_NEWEST_ISSUES_PAGE = 10

# The `type` that the contents API gives an entry that is a file and one that is a directory; a
# symlink and a submodule have others.
_FILE_ENTRY = "file"
_DIR_ENTRY = "dir"
# The `type` that GraphQL gives an entry of a directory that is a file.
_BLOB_ENTRY = "blob"

_ESCAPED_RATE_LIMIT = GRAPHQL_RATE_LIMIT_SELECTION.replace("{", "{{").replace("}", "}}")
_REPOSITORY = (
    "query($owner: String!, $name: String!{params}) {{ "
    f"{_ESCAPED_RATE_LIMIT} "
    "repository(owner: $owner, name: $name) {{ {selection} }} }}"
)
_IS_PRIVATE_QUERY = _REPOSITORY.format(params="", selection="isPrivate")
# The facts of one repository for the reference step (#4672), in one read: what the gates and the
# rank need, the commit at the head of the default branch, and the objects at `HEAD:tests` and
# `HEAD:test`.
_REFERENCE_FACTS_QUERY = _REPOSITORY.format(
    params="",
    selection=(
        "nameWithOwner url isPrivate description isArchived isFork pushedAt stargazerCount "
        "licenseInfo { spdxId } defaultBranchRef { target { oid } } "
        'tests: object(expression: "HEAD:tests") { __typename } '
        'test: object(expression: "HEAD:test") { __typename }'
    ),
)
_CLOSURES_QUERY = _REPOSITORY.format(
    params=", $first: Int!, $number: Int!",
    selection=(
        "issue(number: $number) { timelineItems(first: $first, "
        "itemTypes: [CLOSED_EVENT, REOPENED_EVENT]) { totalCount nodes { __typename "
        "... on ClosedEvent { createdAt stateReason duplicateOf { "
        "... on Issue { number } ... on PullRequest { number } } } "
        "... on ReopenedEvent { createdAt } } } }"
    ),
)
_FILE_TEXTS_QUERY = _REPOSITORY.format(
    params=", $expression: String!",
    selection=(
        "object(expression: $expression) { ... on Tree { entries { path type "
        "object { ... on Blob { text isTruncated } } } } }"
    ),
)
_BODY_EDITS_LIMIT = 3
_BODY_EDITS_QUERY = _REPOSITORY.format(
    params=", $first: Int!, $number: Int!",
    selection=(
        "issue(number: $number) { userContentEdits(first: $first) { "
        "nodes { editedAt diff editor { login } } } }"
    ),
)
_RENAMES_QUERY = _REPOSITORY.format(
    params=", $first: Int!, $number: Int!",
    selection=(
        "issue(number: $number) { timelineItems(first: $first, "
        "itemTypes: [RENAMED_TITLE_EVENT]) { totalCount nodes { __typename "
        "... on RenamedTitleEvent { createdAt actor { __typename } } } } }"
    ),
)


def _wire_value(value: str | date) -> str:
    """A milestone field as GitHub's REST API takes it; a due date becomes a timestamp."""
    return f"{value.isoformat()}T00:00:00Z" if isinstance(value, date) else str(value)


def repository_file_args(repo: str, path: str, *, ref: str | None) -> list[str]:
    """The `gh` arguments that read the raw text of `path` on `ref` through the contents API."""
    query = f"?ref={quote(ref, safe='')}" if ref else ""
    return ["api", "-H", CONST_GH_RAW_CONTENT_ACCEPT, f"repos/{repo}/contents/{quote(path)}{query}"]


def milestones_endpoint(repo: str) -> str:
    """The REST listing of every milestone of `repo`, open and closed."""
    return f"repos/{repo}/milestones?state=all"


def pulls_endpoint(repo: str) -> str:
    """The REST listing of the open pull requests of `repo`."""
    return f"repos/{repo}/pulls?state=open"


def closed_pulls_endpoint(repo: str) -> str:
    """The REST listing of the closed pull requests of `repo`."""
    return f"repos/{repo}/pulls?state=closed"


def branches_endpoint(repo: str) -> str:
    """The REST listing of the branches of `repo`."""
    return f"repos/{repo}/branches"


def labels_endpoint(repo: str) -> str:
    """The REST listing of the labels of `repo`."""
    return f"repos/{repo}/labels"


def issues_endpoint(repo: str, query: str = "state=all") -> str:
    """The REST listing of `repo`'s issues that `query` selects, every one by default."""
    return f"repos/{repo}/issues?{query}"


def listing_path(endpoint: str, per_page: int = DEFAULT_GH_REST_PER_PAGE) -> str:
    """The path the GitHub session reads the REST listing `endpoint` from, `per_page` entries
    a page, a full page by default; the session follows each page's `Link: rel="next"`."""
    separator = "&" if "?" in endpoint else "?"
    return f"/{endpoint}{separator}per_page={per_page}"


def newest_issues_path(repo: str) -> str:
    """The path of the one page that the newest issue of `repo` is read from: the issue listing
    newest first, by the time each issue or pull request opened (#4540)."""
    return listing_path(issues_endpoint(repo, _NEWEST_ISSUES_QUERY), _NEWEST_ISSUES_PAGE)


# The argument builders below are pure: the store runs what they return, and a dry run's request
# plan (`roadmap/request_plan.py`) lists the same argv with a placeholder in angle brackets
# wherever a value needs a read (#1125). A number may be given as such a placeholder.
Number = int | str


def _segment(value: str) -> str:
    """`value` as one URL path segment; a placeholder stays readable."""
    return value if value.startswith("<") and value.endswith(">") else quote(value, safe="")


def repository_query_args(repo: str, query: str, **variables: Number) -> list[str]:
    """A GraphQL read about `repo`, with its integer variables."""
    owner, name = repo.split("/", 1)
    typed = [part for key, value in variables.items() for part in ("-F", f"{key}={value}")]
    return [
        "api",
        "graphql",
        "-f",
        f"query={query}",
        "-f",
        f"owner={owner}",
        "-f",
        f"name={name}",
    ] + typed


def issue_args(repo: str, number: Number) -> list[str]:
    return ["api", f"repos/{repo}/issues/{number}"]


def issue_edit_args(repo: str, number: Number) -> list[str]:
    """The REST write of issue `number`, its fields as JSON on stdin (`issue_edit`)."""
    return ["api", "-X", "PATCH", f"repos/{repo}/issues/{number}", "--input", "-"]


def issue_edit(
    *, labels: Sequence[str] | None = None, body: str | None = None, title: str | None = None
) -> str:
    """The stdin of an `issue_edit_args` write: the labels that replace the issue's, its whole
    body and its title, each only when given."""
    fields: dict[str, Any] = {}
    if title is not None:
        fields["title"] = title
    if labels is not None:
        fields["labels"] = list(labels)
    if body is not None:
        fields["body"] = body
    return json.dumps(fields)


def issue_close(reason: CloseReason) -> str:
    """The stdin of an `issue_edit_args` write that closes the issue for `reason`."""
    return json.dumps({"state": GitHubState.CLOSED.value, "state_reason": reason.value})


def repository_issue_events_endpoint(repo: str) -> str:
    """The REST listing of every issue event of `repo`, newest first."""
    return f"repos/{repo}/issues/events"


def blocked_by_endpoint(repo: str, number: int) -> str:
    """The REST listing of the issues that block issue `number` of `repo` (#1127)."""
    return f"repos/{repo}/issues/{number}/dependencies/blocked_by"


def repository_of(url: str) -> str | None:
    """The `owner/name` repository of an API URL such as
    `https://api.github.com/repos/dan-petty/infra`, or None when the URL names no repository
    (#6519). The two path segments after `/repos/` give the name, so a GitHub Enterprise host
    works the same way."""
    _, mark, after = url.partition("/repos/")
    if not mark:
        return None
    parts = after.split("/")
    if len(parts) < 2 or not parts[0] or not parts[1]:
        return None
    return f"{parts[0]}/{parts[1]}"


def issue_events_endpoint(repo: str, number: Number) -> str:
    """The REST listing of the events of issue `number` of `repo`, oldest first (#2919)."""
    return f"repos/{repo}/issues/{number}/events"


def comments_endpoint(repo: str, number: Number) -> str:
    return f"repos/{repo}/issues/{number}/comments"


def pull_files_endpoint(repo: str, number: Number) -> str:
    """The REST listing of the files that pull request `number` changed (#5509)."""
    return f"repos/{repo}/pulls/{number}/files"


def repository_comments_endpoint(repo: str, since: datetime | None) -> str:
    """The REST listing of every comment on the issues and pull requests of `repo`, newest
    created first, with only those changed at or after `since` when it is given. GitHub filters
    `since` on the time a comment was last changed, not on the time it was created (#2754)."""
    query = "sort=created&direction=desc"
    if since is not None:
        query += f"&since={as_utc(since):%Y-%m-%dT%H:%M:%SZ}"
    return f"repos/{repo}/issues/comments?{query}"


def milestone_edit_args(repo: str, number: Number, fields: Sequence[tuple[str, str]]) -> list[str]:
    """The REST write that changes `fields` of milestone `number`."""
    flags = [part for name, value in fields for part in ("-f", f"{name}={value}")]
    return ["api", "-X", "PATCH", f"repos/{repo}/milestones/{number}", *flags]


def create_issue_args(repo: str, title: str, body: str, labels: Sequence[str] = ()) -> list[str]:
    fields = [("title", title), ("body", body), *(("labels[]", label) for label in labels)]
    flags = [part for name, value in fields for part in ("-f", f"{name}={value}")]
    return ["api", "-X", "POST", f"repos/{repo}/issues", *flags]


_FIELD_FLAGS: Final[frozenset[str]] = frozenset({"-f", "-F", "--input", "--raw-field"})


def gh_command_name(args: Sequence[str]) -> str:
    """The `gh` command of `args`, named up to the first field flag: the subcommand and its
    endpoint, without the title, the body or the labels that a field value carries (#5269)."""
    named: list[str] = ["gh"]
    for arg in args:
        if arg in _FIELD_FLAGS:
            break
        named.append(arg)
    return " ".join(named)


def add_sub_issue_args(repo: str, parent: Number, child_id: Number) -> list[str]:
    return [
        "api",
        "-X",
        "POST",
        f"repos/{repo}/issues/{parent}/sub_issues",
        "-F",
        f"sub_issue_id={child_id}",
    ]


def add_blocked_by_args(repo: str, blocked: Number, blocker_id: Number) -> list[str]:
    return [
        "api",
        "-X",
        "POST",
        f"repos/{repo}/issues/{blocked}/dependencies/blocked_by",
        "-F",
        f"issue_id={blocker_id}",
    ]


def comment_args(repo: str, number: Number, body: str) -> list[str]:
    return ["api", "-X", "POST", comments_endpoint(repo, number), "-f", f"body={body}"]


def comment_edit_args(repo: str, comment_id: Number, body: str) -> list[str]:
    """The `PATCH` that writes `body` as the text of one issue comment (#6197)."""
    return [
        "api",
        "-X",
        "PATCH",
        f"repos/{repo}/issues/comments/{comment_id}",
        "-f",
        f"body={body}",
    ]


def label_args(repo: str, number: Number, label: str) -> list[str]:
    return ["api", "-X", "POST", f"repos/{repo}/issues/{number}/labels", "-f", f"labels[]={label}"]


def unlabel_args(repo: str, number: Number, label: str) -> list[str]:
    return ["api", "-X", "DELETE", f"repos/{repo}/issues/{number}/labels/{_segment(label)}"]


def delete_branch_args(repo: str, name: str) -> list[str]:
    """The `gh` arguments that delete remote branch `name` from `repo` (#8937)."""
    encoded = name if name.startswith("<") and name.endswith(">") else quote(name, safe="/")
    return ["api", "-X", "DELETE", f"repos/{repo}/git/refs/heads/{encoded}"]


def advisory_args(value: str) -> list[str]:
    return ["api", f"advisories/{_segment(value)}"]


def workflow_run_args(repo: str, value: str) -> list[str]:
    return ["api", f"repos/{repo}/actions/runs/{_segment(value)}"]


def commit_args(repo: str, value: str) -> list[str]:
    return ["api", f"repos/{repo}/commits/{_segment(value)}"]


def path_commits_args(repo: str, path: str) -> list[str]:
    """The `gh` arguments that read the newest commit on the default branch that changed
    `path`: the commits listing gives the newest first, and one a page."""
    return ["api", f"repos/{repo}/commits?path={_segment(path)}&per_page=1"]


def repository_args(full_name: str) -> list[str]:
    """The `gh` arguments that read the repository `full_name`."""
    return ["api", f"repos/{full_name}"]


def latest_release_args(full_name: str) -> list[str]:
    """The `gh` arguments that read the latest release of the repository `full_name`; GitHub
    answers 404 for a repository with none."""
    return ["api", f"repos/{full_name}/releases/latest"]


def sbom_args(repo: str) -> list[str]:
    """The `gh` arguments that read the SPDX SBOM that the dependency graph of `repo` exports."""
    return ["api", f"repos/{repo}/dependency-graph/sbom"]


def reference_facts_args(full_name: str) -> list[str]:
    """The `gh` arguments that read the facts of the repository `full_name` for the reference
    step."""
    return repository_query_args(full_name, _REFERENCE_FACTS_QUERY)


def code_search_path(query: str, limit: int) -> str:
    """The path of the one page of GitHub's code search that answers `query` with at most
    `limit` files."""
    return f"/search/code?{urlencode({'q': query, 'per_page': limit})}"


def repository_search_path(query: str, limit: int) -> str:
    """The path of the one page of GitHub's repository search that answers `query` with at most
    `limit` repositories."""
    return f"/search/repositories?{urlencode({'q': query, 'per_page': limit})}"


def is_private_args(repo: str) -> list[str]:
    """The `gh` arguments that query whether `repo` is private."""
    return repository_query_args(repo, _IS_PRIVATE_QUERY)


def file_texts_args(repo: str, directory: str) -> list[str]:
    """The `gh` arguments that read the text of each file directly in `directory` on the default
    branch, in one request (#11445)."""
    return repository_query_args(repo, _FILE_TEXTS_QUERY, expression=f"HEAD:{directory}")


def closures_args(repo: str, number: Number) -> list[str]:
    return repository_query_args(
        repo, _CLOSURES_QUERY, first=DEFAULT_GH_ISSUE_TIMELINE_LIMIT, number=number
    )


def body_edits_args(repo: str, number: Number) -> list[str]:
    """The `gh` arguments that read the newest body edits of issue `number` (#9783)."""
    return repository_query_args(repo, _BODY_EDITS_QUERY, first=_BODY_EDITS_LIMIT, number=number)


def renames_args(repo: str, number: Number) -> list[str]:
    """The `gh` arguments that read the title changes on the timeline of issue `number`."""
    return repository_query_args(
        repo, _RENAMES_QUERY, first=DEFAULT_GH_ISSUE_TIMELINE_LIMIT, number=number
    )


# ── Adapter ───────────────────────────────────────────────────────────────────


def _parse_revalidate_response(
    proc: subprocess.CompletedProcess[str], fallback_etag: str | None
) -> tuple[int | None, str | None, str]:
    """Extract the HTTP status, ETag, and body from `proc`."""
    if proc.returncode != 0:
        return gh_http_status(proc.stderr or proc.stdout or ""), fallback_etag, ""
    status, headers, body = parse_gh_include_output(proc.stdout or "")
    return status, headers.get("etag") or fallback_etag, body


def _compare_with_read(item: Item, body: str, *, replaces_text: bool, operation: str) -> None:
    """Compare `body`, the text that the issue of `item` holds at the write, with the text that
    `item` was read with. A write that replaces the text is refused when they differ (#11968). A
    write of the record alone keeps the new text, and the difference is counted."""
    if replaces_text:
        require_same_body(f"#{item.number}", item.body, body, operation)
    # An earlier write from the same read can add the close of an open block (#6729).
    elif body != item.body and body != closed_body(item.body):
        emit(ROADMAP_RECORD_LOST_EDIT_TOTAL, 1)


def _find_lost_body_edit(
    edits: Sequence[_BodyEditPayload],
    *,
    number: int,
    written: str,
    before_raw_body: str,
    before_updated_at: datetime | None,
) -> _BodyEditPayload | None:
    """Return the newest body edit that changed the text outside the record block between the
    store's `GET` and its `PATCH`, or None when no body text edit was overwritten (#9783).

    `edits` is newest-first as GitHub returns `userContentEdits(first: 3)`. The store's own
    `PATCH` edit (`diff == written`) is excluded, scanning stops once the pre-`GET` revision
    (`diff == before_raw_body` or `edited_at < before_updated_at`) is reached, and record-only
    writes that keep the same body text are left to the mark-repair path (#4555).
    """
    own_idx = next((idx for idx, edit in enumerate(edits) if edit.diff == written), None)
    if own_idx is None:
        return None
    before_person_body, _ = split_record(before_raw_body, issue=f"#{number}")
    for edit in edits[own_idx + 1 :]:
        if edit.diff == before_raw_body:
            break
        if before_updated_at is not None and edit.edited_at < before_updated_at:
            break
        if edit.diff is None or edit.diff == written:
            continue
        edit_person_body, _ = split_record(edit.diff, issue=f"#{number}")
        if edit_person_body != before_person_body and edit_person_body != closed_body(
            before_person_body
        ):
            return edit
    return None


def _place_of(answer: _IssuePayload) -> str:
    """Where `answer` is on GitHub, as `<owner>/<name>#<number>`, or `#<number>` when the answer
    names no repository: two validated values, so the text is safe in a log line."""
    named = answer.repository
    return f"{'' if named is None else named.display}#{answer.number}"


class GitHubRoadmapStore(RoadmapStore):
    """The roadmap on GitHub, read and written as whoever `gh` is logged in as. One store lives
    for one command or one Service round: it keeps the listing of every issue for its life."""

    def __init__(
        self,
        repo: str,
        *,
        runner: GhRunner = run_gh,
        session: ListingSession | None = None,
        listing: ListingRead | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        state_client: ValkeyClient | None = None,
        clone_path: Path | None = None,
    ) -> None:
        self._repo = repo
        # The time now, which the guard against a repeated job comment reads (#4793).
        self._clock = clock
        # Optional Valkey client for cross-process job record locking (#4564).
        self._state_client = state_client
        # The REST listings are read through this session, or the process's when it is None.
        self._session = session
        # How every issue is read: in full when None, else from a snapshot and its changes.
        self._incremental = listing
        self._runner = runner
        # Every issue and pull request by number, read once when first needed.
        self._all: dict[int, IssueRecord] | None = None
        # The value this store last wrote to each field of each issue.
        self._written: dict[tuple[int, ItemField], str | None] = {}
        # The numbers that the store logged as no issue of the repository (`_gone`).
        self._left: set[int] = set()
        # The name that GitHub gives the repository now, read for the first answer that holds
        # a requested number and another repository name (#7337).
        self._name = CurrentName(repo, self._full_name)
        # When the newest commit that changed each path refine reads was made (#2005).
        self._path_changes: dict[str, datetime | None] = {}
        # Optional lane clone used by `path_changed_at` to read commit times locally (#9209).
        self._clone_path: Path | None = clone_path
        self._clone_ref: str | None = None

    @property
    def clone_path(self) -> Path | None:
        """The local repository clone used for commit-time reads, or None (#9209)."""
        return self._clone_path

    def set_clone_path(self, clone_path: Path | None) -> None:
        """Attach or detach the local lane clone used by `path_changed_at` (#9209)."""
        self._clone_path = clone_path
        self._clone_ref = None

    def _resolve_clone_ref(self, clone: Path) -> str:
        """Return `refs/remotes/origin/HEAD` when present in `clone`, else `HEAD` (#9209)."""
        if self._clone_ref is not None:
            return self._clone_ref
        from devops_cli.core.process import run_subprocess

        probe = run_subprocess(
            [CONST_GIT_CLI, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/HEAD"],
            cwd=clone,
            check=False,
            quiet=True,
        )
        self._clone_ref = "refs/remotes/origin/HEAD" if probe.returncode == 0 else "HEAD"
        return self._clone_ref

    def _path_changed_at_from_clone(self, clone: Path, path: str) -> datetime | None:
        """Read the committer timestamp of the newest commit on `path` from `clone` (#9209)."""
        from devops_cli.core.process import run_subprocess

        ref = self._resolve_clone_ref(clone)
        res = run_subprocess(
            [
                CONST_GIT_CLI,
                "--literal-pathspecs",
                "log",
                "-1",
                "--format=%cI",
                ref,
                "--",
                path,
            ],
            cwd=clone,
            check=True,
            quiet=True,
        )
        raw = (res.stdout or "").strip()
        if not raw:
            return None
        return as_utc(datetime.fromisoformat(raw))

    # ── Milestones ──

    def milestones(self) -> list[Milestone]:
        """Every milestone, open and closed, by due date and then by number."""
        listing = self._listing(milestones_endpoint(self._repo), _MILESTONE, "milestones")
        return sorted((payload.milestone() for payload in listing), key=milestone_order)

    def milestone(self, name: str) -> Milestone | None:
        """The milestone with the exact title `name`, else the one numbered `name`, or None."""
        return find_milestone(self.milestones(), name)

    def edit_milestone(
        self,
        name: str,
        *,
        title: str | None = None,
        description: str | None = None,
        due_on: date | None = None,
        state: GitHubState | None = None,
    ) -> Milestone:
        """Change only the given fields of the milestone `name` names, raising if there is none."""
        milestones = self.milestones()
        current = require_milestone(milestones, name, "roadmap.milestone.edit")
        edits = milestone_edits(
            milestones, current, title=title, description=description, due_on=due_on, state=state
        )
        if not edits:
            return current
        wire = [(field_name, _wire_value(value)) for field_name, value in edits.items()]
        action = f"edit milestone #{current.number}"
        written = self._write(milestone_edit_args(self._repo, current.number, wire), action)
        return self._validate(written, _MILESTONE, f"milestone after {action}").milestone()

    def close_milestone(self, name: str) -> Milestone:
        """Close the milestone `name` names, raising if there is none."""
        return self.edit_milestone(name, state=GitHubState.CLOSED)

    # ── Items ──

    def item(self, number: int, *, fresh: bool = False) -> Item | None:
        """The Item numbered `number`, from one read of its issue, or None when the issue holds
        no Priority, is a pull request or does not exist, its author is in
        `roadmap.skip_authors`, or it is the onboarding issue of the Service
        (`no_item_reason`)."""
        found = self.issue(number, fresh=fresh)
        return None if found is None else next(iter(select_items([found])), None)

    def issue(self, number: int, *, fresh: bool = False) -> IssueRecord | None:
        """The issue numbered `number`, Item or not, from one read, or None when it is a pull
        request or does not exist."""
        row = request_labels().get("row", "")
        cached = self._cached_issue(number)
        if cached is not None and not fresh and cached.is_fresh():
            emit(BRAIN_CACHE_TOTAL, 1, {"row": row, "result": "hit"})
            return cached.record

        emit(BRAIN_CACHE_TOTAL, 1, {"row": row, "result": "miss"})
        if cached is not None:
            return self._revalidate_issue(number, cached)

        found = self._read_issue(number, f"issue #{number}")
        if found is None or found.pull_request is not None:
            return None
        record = found.record()
        self._remember_issue(CachedIssue(record=record, etag=None, checked_at=datetime.now(UTC)))
        if self._all is not None:
            self._all = self._all | {record.number: record}
        return record

    def _cached_issue(self, number: int) -> CachedIssue | None:
        """The brain entry of issue `number`. The shared tier holds the entries of a private
        repository only for the `sweep` ACL user, so the cache takes the visibility from the read
        of this store when the process holds no answer (#7292). An entry whose record names
        another number or another repository is not the issue: the store removes it and gives
        None, so the caller reads GitHub (#7331)."""
        entry = cached_issue(self._repo, number, is_private=self.repository_is_private)
        if entry is None:
            return None
        record = entry.record
        if self._is_requested(number, record.number, page_repository(record.url)):
            return entry
        logger.warning(
            "The brain entry of issue #%d of %s names another issue, so the store removes it.",
            number,
            self._repo,
        )
        self._forget_issue(number)
        return None

    def _forget_issue(self, number: int) -> None:
        """Remove the brain entry of issue `number`, with the visibility read of this store as
        `_cached_issue` has it."""
        forget_issue(self._repo, number, is_private=self.repository_is_private)

    def _remember_issue(self, entry: CachedIssue) -> None:
        """Write `entry` to the brain, with the visibility read of this store as `_cached_issue`
        has it: the entry of a private repository stays out of the shared tier (#7292)."""
        remember_issue(self._repo, entry, is_private=self.repository_is_private)

    def _revalidate_issue(self, number: int, entry: CachedIssue) -> IssueRecord | None:
        """Revalidate a stale cached issue with a conditional GET carrying its ETag."""
        args = [*issue_args(self._repo, number), "--include"]
        if entry.etag:
            args.extend(["-H", f"If-None-Match: {entry.etag}"])
        proc = self._run(args)
        status, etag, body = _parse_revalidate_response(proc, entry.etag)
        now = datetime.now(UTC)

        if status == HTTPStatus.NOT_MODIFIED:
            new_entry = entry.model_copy(update={"checked_at": now, "etag": etag})
            self._remember_issue(new_entry)
            return new_entry.record

        if status in NO_ISSUE_STATUSES:
            self._gone(number, status=status)
            return None

        if proc.returncode != 0 and status != HTTPStatus.OK:
            raise self._failure(proc, args, f"revalidate issue #{number}", "roadmap.read")

        payload = self._answered(
            number, self._validate(body or proc.stdout or "", _ISSUE, f"issue #{number}")
        )
        if payload is None or payload.pull_request is not None:
            return None
        record = payload.record()
        new_entry = CachedIssue(record=record, etag=etag, checked_at=now)
        self._remember_issue(new_entry)
        if self._all is not None:
            self._all = self._all | {record.number: record}
        return record

    def items(self, *, milestone: int | None = None) -> list[Item]:
        """Every Item, open and closed, or only those in the milestone numbered `milestone`."""
        if milestone is None:
            return select_items(self._every_issue())
        return select_items(self._read_issues(f"milestone={milestone}&state=all"))

    def backlog(self) -> list[Item]:
        """The open Items in no milestone."""
        return select_items(self._read_issues("milestone=none&state=open"))

    def open_issues(self) -> list[IssueRecord]:
        """The open issues, Item or not: selected from the held incremental listing when the store
        uses one (#9199), else from the `state=open` listing: one page for each 100 open issues and
        pull requests, and no read of the closed ones."""
        found = (
            self._read_issues("state=open")
            if self._incremental is None
            else [issue for issue in self._every_issue() if issue.state is GitHubState.OPEN]
        )
        return [issue for issue in found if not issue.pull_request]

    def open_items(self) -> list[Item]:
        """The open Items among `open_issues`."""
        return select_items(self.open_issues())

    def open_pulls(self) -> list[OpenPull]:
        """The open pull requests, one page for each 100."""
        listing = self._listing(pulls_endpoint(self._repo), _PULL, "pull requests")
        return [pull.pull() for pull in listing]

    def closed_pulls(self) -> list[ClosedPull]:
        """The closed pull requests, one page for each 100 (#8937)."""
        listing = self._listing(
            closed_pulls_endpoint(self._repo), _CLOSED_PULL, "closed pull requests"
        )
        return [pull.closed_pull() for pull in listing]

    def branch_names(self) -> set[str]:
        """The branch names of the repository, one page for each 100 (#8345)."""
        listing = self._listing(branches_endpoint(self._repo), _BRANCH, "branches")
        return {branch.name for branch in listing}

    def branch_heads(self) -> list[BranchHead]:
        """The repository branches and their head commit SHAs, one page for each 100 (#8937)."""
        listing = self._listing(branches_endpoint(self._repo), _BRANCH, "branches")
        return [BranchHead(name=branch.name, head_sha=branch.commit.sha) for branch in listing]

    def commit_at(self, sha: str) -> datetime | None:
        """When commit `sha` was committed, or None when unavailable (#8937)."""
        if not sha:
            return None
        try:
            detail = self._read(commit_args(self._repo, sha), _COMMIT_DETAIL, f"commit {sha}")
        except GitHubFileNotFoundError:
            return None
        return detail.committed_at

    def delete_branch(self, name: str) -> None:
        """Delete remote branch `name` (#8937)."""
        try:
            self._write(
                delete_branch_args(self._repo, name),
                f"delete branch {name}",
                permission="contents: write",
            )
        except GitHubFileNotFoundError:
            return

    def labelled_pulls(self, label: str) -> list[int]:
        """The numbers of the open pull requests that hold `label`, lowest first, from the listing
        of every issue that the store keeps: the issue listing of GitHub holds the pull requests
        with their labels, so after a read of `items` the count sends no request (#5470)."""
        return sorted(
            issue.number
            for issue in self._every_issue()
            if issue.pull_request and issue.state is GitHubState.OPEN and label in issue.labels
        )

    def failed_checks(self, head_sha: str) -> bool:
        """Whether a check of the commit `head_sha` failed in its latest run, read through the
        listing session. A read that GitHub does not answer raises, so no draft shows as passing
        (#3494)."""
        owner, _, name = self._repo.partition("/")
        summary = read_check_runs(owner, name, head_sha, session=self._listing_session())
        if summary.unread_reason:
            raise GitHubUnreadError(summary.unread_reason, operation="check_runs")
        return summary.fail_count > 0

    def repository_labels(self) -> list[RepositoryLabel]:
        """The labels of the repository, one page for each 100."""
        listing = self._listing(labels_endpoint(self._repo), _LABEL, "labels")
        return [label.label() for label in listing]

    def candidates(self) -> list[Candidate]:
        """The open issues of the repository that hold no Priority."""
        return select_candidates(self._every_issue())

    def changes_since(self, since: datetime, *, except_actor: str | None = None) -> list[Change]:
        """The issue changes the issue events report at or after `since`, oldest first (#1360),
        without those `except_actor` made; an empty actor leaves out nothing."""
        cutoff = as_utc(since)
        skipped = except_actor or None
        events = self._listing(
            repository_issue_events_endpoint(self._repo),
            _EVENT,
            "issue events",
            ends=lambda event: event.created_at < cutoff,
        )
        return [
            change
            for event in reversed(events)
            if (change := event.change()) is not None
            and change.at >= cutoff
            and (skipped is None or change.actor != skipped)
        ]

    def newest_issue_number(self) -> int | None:
        """The number of the newest issue that is no pull request, from the first page of the
        issue listing, newest first (#4540). The session sends the read with the ETag of its last
        answer, so a page that did not change costs a 304. A page that holds only pull requests
        gives None, and the store asks for no later page."""
        page = self._listing_session().paginate(newest_issues_path(self._repo))
        for found in islice(page, _NEWEST_ISSUES_PAGE):
            issue = self._validate_entry(found, _ISSUE, "issues")
            if issue.pull_request is None:
                return issue.number
        return None

    def label_changes(self, number: int) -> list[Change]:
        """The labeled and unlabeled events of issue `number` from its own listing, oldest first:
        GitHub lists an issue's events in that order, so the order is kept (#2919)."""
        events = self._listing_below(
            number, issue_events_endpoint(self._repo, number), _ISSUE_EVENT, f"#{number} events"
        )
        return [change for event in events if (change := event.change(number)) is not None]

    @contextmanager
    def _record_write_lock(self, number: int) -> Iterator[RecordLockGuard]:
        """Admit GET and PATCH in `RequestWindows` first, then acquire the record lock (#4564)."""
        with (
            pre_admitted_requests(reads=1, mutations=1),
            acquire_record_lock(
                self._repo,
                number,
                client=self._state_client,
                process_lock=_JOB_RECORD_LOCK,
            ) as guard,
        ):
            yield guard

    def set_field(
        self,
        item: Item,
        field: ItemField,
        value: str | None,
        *,
        marks: Mapping[Any, str | int | None] | None = None,
        body: str | None = None,
    ) -> None:
        """Replace the field's label family and record the value, with `marks`, in one `PATCH`
        of the issue, after one read of it. The value joins the job record the issue holds at
        that read, not the one `item` was read with, so two writes from one read both stay
        recorded. A field someone changed since the store read it raises before any write,
        unless the issue already holds `value` (ADR 0042)."""
        operation = "roadmap.item.set_field"
        require_value(field, value, operation)
        with self._record_write_lock(item.number) as lock_guard:
            issue = self._require_issue(item.number, operation)
            now = item_of(issue.record()).field_value(field)
            read = self._written.get((item.number, field), item.field_value(field))
            require_unchanged(f"#{item.number}", field, read, now, value, operation)
            labels = relabeled(issue.label_names, field, value)
            self._edit_issue(
                issue,
                labels=labels,
                changes={field: value, **(marks or {})},
                text=body,
                method="set_field",
                item=item,
                lock_guard=lock_guard,
            )
            self._written[(item.number, field)] = value

    def set_fields(
        self,
        item: Item,
        fields: Mapping[ItemField, str | None],
        *,
        body: str | None = None,
    ) -> None:
        """Replace the label family of each field and record each value in one `PATCH` of the
        issue, after one read of it. A field someone changed since the store read it raises
        before any write, unless the issue already holds its `fields` value (#4452)."""
        operation = "roadmap.item.set_fields"
        if not fields:
            return
        for field, value in fields.items():
            require_value(field, value, operation)
        with self._record_write_lock(item.number) as lock_guard:
            issue = self._require_issue(item.number, operation)
            held = item_of(issue.record())
            for field, value in fields.items():
                read = self._written.get((item.number, field), item.field_value(field))
                require_unchanged(
                    f"#{item.number}", field, read, held.field_value(field), value, operation
                )
            labels = issue.label_names
            for field, value in fields.items():
                labels = relabeled(labels, field, value)
            self._edit_issue(
                issue,
                labels=labels,
                changes=dict(fields),
                text=body,
                method="set_fields",
                item=item,
                lock_guard=lock_guard,
            )
            for field, value in fields.items():
                self._written[(item.number, field)] = value

    def set_marks(
        self,
        item: Item,
        marks: Mapping[Any, str | int | None],
        *,
        body: str | None = None,
        unchanged: ItemField | None = None,
    ) -> None:
        """Set or clear a job's marks in the Item's job record, as its issue holds it now, in
        one `PATCH` of the body after one read of the issue. A field named by `unchanged` that
        someone changed since the store read it raises before any write (ADR 0042)."""
        operation = "roadmap.item.set_marks"
        with self._record_write_lock(item.number) as lock_guard:
            issue = self._require_issue(item.number, operation)
            if unchanged is not None:
                now = item_of(issue.record()).field_value(unchanged)
                read = self._written.get((item.number, unchanged), item.field_value(unchanged))
                require_unchanged(f"#{item.number}", unchanged, read, now, read, operation)
            self._edit_issue(
                issue,
                changes=marks,
                text=body,
                method="set_marks",
                item=item,
                lock_guard=lock_guard,
            )

    # ── Issues ──

    def issues(self) -> list[IssueRecord]:
        """Every issue, open and closed, Item or not; never pull requests."""
        return [issue for issue in self._every_issue() if not issue.pull_request]

    def listing(self) -> list[IssueRecord]:
        """Every issue and pull request, open and closed, the highest number first (#4692)."""
        return self._every_issue()

    def _reconcile_timed_out_create(
        self, title: str, labels: Sequence[str]
    ) -> _IssuePayload | None:
        """Read one page of newest issues after exit 124 and match open issue by title and source label."""
        source_labels = frozenset(label for label in labels if label.startswith("source/"))
        try:
            page = self._listing_session().paginate(newest_issues_path(self._repo))
            for found in islice(page, _NEWEST_ISSUES_PAGE):
                issue = self._validate_entry(found, _ISSUE, "issues")
                if (
                    issue.pull_request is None
                    and issue.state == GitHubState.OPEN
                    and issue.title == title
                    and source_labels <= set(issue.label_names)
                ):
                    return issue
        except GitHubRateLimitError, GitHubUnauthenticatedError:
            raise
        except GitHubOperationError:
            return None
        return None

    def create_issue(self, title: str, body: str, *, labels: Sequence[str] = ()) -> IssueRecord:
        """Open an issue with `title`, `body` and `labels`, returning it."""
        args = create_issue_args(self._repo, title, body, labels)
        action = f"open the issue {title!r}"
        proc = self._run(args)
        if proc.returncode == 0:
            written = proc.stdout or ""
            return self._kept(self._validate(written, _ISSUE, "issue after it was opened"))
        if proc.returncode == 124:
            found = self._reconcile_timed_out_create(title, labels)
            if found is not None:
                return self._kept(found)
        # GitHub can hold the issue when its answer was lost, so the next read of the listing asks
        # GitHub again (#11368).
        self._all = None
        raise self._failure(proc, args, action, "roadmap.write")

    def blocked_by(
        self, number: int, *, service_repos: Collection[str] | None = None
    ) -> list[int | str]:
        """The blockers of issue `number` from its listing of blockers (#1127, #6519): the number
        of each issue of this repository, and `owner/name#<n>` for a blocker of another
        `service.repos` repository, in the spelling that `service.repos` gives. A blocker of a
        repository outside `service.repos` is left out, because the round cannot read its state.
        The repository of a blocker comes from the two path segments after `/repos/` of its
        `repository_url`, so a GitHub Enterprise host works the same way."""
        from devops_cli.roadmap.refine.refine import _allowed_wait_repos

        listing = self._listing_below(
            number, blocked_by_endpoint(self._repo, number), _BLOCKER, f"the blockers of #{number}"
        )
        here = f"/repos/{self._repo}"
        allowed = _allowed_wait_repos(service_repos)
        found: list[int | str] = []
        for blocker in listing:
            url = blocker.repository_url
            if url is None or url.endswith(here):
                found.append(blocker.number)
                continue
            repo = repository_of(url)
            canonical = None if repo is None else allowed.get(repo.casefold())
            if canonical is not None:
                found.append(f"{canonical}#{blocker.number}")
        return found

    def add_sub_issue(self, parent: int, child: int) -> None:
        """Add issue `child` as a sub-issue of issue `parent`."""
        if self._all is None or parent not in self._all:
            self._require_issue(parent, "roadmap.add_sub_issue")
        child_id = None
        if self._all is not None and child in self._all and self._all[child].id:
            child_id = self._all[child].id
        if child_id is None:
            child_payload = self._require_issue(child, "roadmap.add_sub_issue")
            child_id = child_payload.id
        self._write(
            add_sub_issue_args(self._repo, parent, child_id),
            f"link #{child} as a sub-issue of #{parent}",
        )
        if self._all is not None:
            if parent in self._all:
                p = self._all[parent]
                self._all[parent] = p.model_copy(update={"sub_issues": p.sub_issues + 1})
            if child in self._all:
                c = self._all[child]
                self._all[child] = c.model_copy(update={"parent": parent})

    def add_blocked_by(self, blocked: int, blocker: int) -> None:
        """Mark issue `blocked` as blocked by issue `blocker`."""
        if self._all is None or blocked not in self._all:
            self._require_issue(blocked, "roadmap.add_blocked_by")
        blocker_id = None
        if self._all is not None and blocker in self._all and self._all[blocker].id:
            blocker_id = self._all[blocker].id
        if blocker_id is None:
            blocker_payload = self._require_issue(blocker, "roadmap.add_blocked_by")
            blocker_id = blocker_payload.id
        self._write(
            add_blocked_by_args(self._repo, blocked, blocker_id),
            f"link #{blocker} as a blocker of #{blocked}",
        )
        if self._all is not None and blocked in self._all:
            b = self._all[blocked]
            self._all[blocked] = b.model_copy(update={"blocked_by": b.blocked_by + 1})

    def read_issue_body(self, number: int) -> str:
        """The body of issue `number`, with no record block, raising if it is not an issue of
        this repository."""
        return self._require_issue(number, "roadmap.issue.read_body").split()[0]

    def write_issue_body(self, number: int, body: str) -> None:
        """Write `body` as the body of issue `number`, with the record block it holds, raising
        if it is not an issue of this repository."""
        with self._record_write_lock(number) as lock_guard:
            issue = self._require_issue(number, "roadmap.issue.write_body")
            self._edit_issue(
                issue, changes={}, text=body, method="write_issue_body", lock_guard=lock_guard
            )

    def comments_on(self, number: int) -> list[IssueComment]:
        """Every comment on issue or pull request `number`, oldest first, raising
        `GitHubNotAnIssueError` when the number is no issue of this repository now."""
        listing = self._listing_below(
            number, comments_endpoint(self._repo, number), _COMMENT, f"#{number} comments"
        )
        return [comment.comment() for comment in listing]

    def fixed_before(self, since: datetime) -> list[IssueRecord]:
        """The issues closed as completed and the pull requests merged at or after `since`, from
        the listing that the store reads once, so the search adds no request (#5509)."""
        return [issue for issue in self._every_issue() if is_fixed_since(issue, since)]

    def pull_paths(self, number: int) -> tuple[str, ...]:
        """The paths that pull request `number` changed, one listing of its files."""
        listing = self._listing(
            pull_files_endpoint(self._repo, number), _PULL_FILE, f"#{number} files"
        )
        return tuple(file.filename for file in listing)

    def comments_since(self, since: datetime | None) -> Iterator[IssueComment]:
        """The comments of the repository, newest first, one page of 100 at a time as the caller
        asks for them: a caller that stops at the first comment it wants reads no later page.
        The session raises on a failed page, as it does for any listing (#2754)."""
        path = listing_path(repository_comments_endpoint(self._repo, since))
        for found in self._listing_session().paginate(path):
            yield self._validate_entry(found, _COMMENT, "comments").comment()

    def path_changed_at(self, path: str) -> datetime | None:
        """When the newest commit on the default branch that changed `path` was made, or None
        when no commit changed it, read once for the store's life (#2005, #9209)."""
        if path not in self._path_changes:
            if self._clone_path is not None:
                self._path_changes[path] = self._path_changed_at_from_clone(self._clone_path, path)
            else:
                commits = self._read(
                    path_commits_args(self._repo, path), _COMMITS, f"the commits of {path}"
                )
                self._path_changes[path] = commits[0].committed_at if commits else None
        return self._path_changes[path]

    def _create_raw_comment(self, number: int, body: str) -> PostedComment:
        action = f"comment on #{number}"
        written = self._write(
            comment_args(self._repo, number, body), action, permission="issues: write"
        )
        return _Posted(self._validate(written, _POSTED_COMMENT, action).html_url or None, True)

    def _actor_login(self) -> str | None:
        return getattr(self._session, "login", None) or None

    def job_comment(self, target: CommentTarget, comment: JobComment) -> PostedComment:
        """Write one job comment (`STATE` or `EVENT`) on issue or pull request `target` (#6200)."""

        def create_fn(rendered: str) -> str | None:
            return self._create_raw_comment(target.number, rendered).url

        return cast(
            PostedComment,
            write_job_comment(
                target.number,
                comment,
                list_comments=lambda: self.comments_on(target.number),
                create_comment=create_fn,
                edit_comment=lambda cid, rendered: self.edit_comment(target.number, cid, rendered),
                actor=self._actor_login(),
                now=self._clock(),
                make_result=lambda url, posted: _Posted(url, posted=posted),
            ),
        )

    def person_comment(self, number: int, body: str) -> PostedComment:
        """Post an unmarked person-authored comment without job repeat deduplication (#6200)."""
        return self._create_raw_comment(number, body)

    def comment(self, number: int, body: str, *, allow_repeat: bool = False) -> PostedComment:
        """Comment `body` on issue `number`, and give the page of the comment that GitHub
        answers (#6194). Unless `allow_repeat` is true (#6378), a repeat of a recent comment of
        the same roadmap job there writes nothing: the store reads the comments of the issue and
        gives the page of that comment (#4793)."""
        if not allow_repeat:
            earlier = refused_repeat(
                number, body, lambda: self.comments_on(number), now=self._clock()
            )
            if earlier is not None:
                return _Posted(earlier.url, posted=False)
        return self._create_raw_comment(number, body)

    def edit_comment(self, number: int, comment_id: int, body: str) -> None:
        """Write `body` as the text of the comment `comment_id` on issue `number`, in one `PATCH`
        of the comment (#6197)."""
        self._write(
            comment_edit_args(self._repo, comment_id, body),
            f"edit comment {comment_id} on #{number}",
            permission="issues: write",
        )

    def close(self, number: int, reason: CloseReason, *, comment: str | None = None) -> None:
        """Read issue `number`, post `comment` on it when given, then close it for `reason` in
        one `PATCH` (#1658). A pull request, a missing issue and a closed issue are refused
        before any write."""
        issue = self._require_issue(number, "roadmap.issue.close")
        if issue.state is GitHubState.CLOSED:
            raise already_closed(number, {"repo": self._repo[:256], "number": number})
        if comment is None:
            self._send_edit(number, issue_close(reason))
            return
        self._create_raw_comment(number, comment)
        try:
            self._send_edit(number, issue_close(reason))
        except GitHubOperationError as exc:
            raise GitHubOperationError(
                f"{exc} The comment is on #{number}, and #{number} is still open. Close it "
                "again with no comment.",
                operation="roadmap.issue.close",
                details={"repo": self._repo, "number": number},
            ) from exc

    # ── What intake reads and writes ──

    def _read_timeline(self, args: list[str], number: int, what: str) -> _TimelinePayload:
        """Read a GraphQL issue timeline, dropping its record and raising `GitHubNotAnIssueError`
        when the issue left the repository (#7363)."""
        try:
            return self._read(args, _TIMELINE, what)
        except GitHubOperationError as failed:
            if self._read_issue(number, f"issue #{number}") is None:
                raise self._not_an_issue(number, "roadmap.read") from failed
            raise

    def closures(self, number: int) -> list[Closure]:
        """Every close and reopen of issue `number` from its timeline, oldest first."""
        timeline = self._read_timeline(
            closures_args(self._repo, number), number, f"#{number} timeline"
        )
        self._require_whole(len(timeline.nodes), timeline.total_count, f"#{number} closes")
        return [node.closure() for node in timeline.nodes]

    def set_title(self, number: int, title: str) -> None:
        """Write `title` as the title of issue `number` in one `PATCH`; the body, the labels and
        the job record stay as they are."""
        self._require_issue(number, "roadmap.issue.set_title")
        self._send_edit(number, issue_edit(title=title))

    def _cached_pull_request(self, number: int) -> CachedPullRequest | None:
        """The brain entry of pull request `number`, using this store's visibility read (#6630)."""
        entry = cached_pull_request(self._repo, number, is_private=self.repository_is_private)
        if entry is None or entry.record.number != number:
            return None
        return entry

    def _remember_pull_request(self, entry: CachedPullRequest) -> None:
        """Write `entry` to the brain under its pull request key, keeping private repositories out
        of the shared tier (#6630)."""
        remember_pull_request(self._repo, entry, is_private=self.repository_is_private)

    def pull_title(self, number: int) -> str | None:
        """The title of pull request `number` in any state: answers from a fresh brain entry with
        no GitHub request, else reads the issues endpoint and remembers the entry (#6630)."""
        row = request_labels().get("row", "")
        cached = self._cached_pull_request(number)
        if cached is not None and cached.is_fresh():
            emit(BRAIN_CACHE_TOTAL, 1, {"row": row, "result": "hit"})
            return cached.record.title

        emit(BRAIN_CACHE_TOTAL, 1, {"row": row, "result": "miss"})
        found = self._read_issue(number, f"pull request #{number}")
        if found is None or found.pull_request is None:
            return None
        pr_record = PullRequestRecord(
            number=found.number,
            title=found.title,
            state=found.state,
            draft=found.draft,
            labels=tuple(lbl.name for lbl in found.labels if lbl.name),
            updated_at=found.updated_at,
        )
        self._remember_pull_request(
            CachedPullRequest(record=pr_record, checked_at=datetime.now(UTC))
        )
        return found.title

    def last_title_rename(self, number: int) -> TitleRename | None:
        """The newest change of the title of issue `number` from its timeline, and whether a
        person made it: its actor is a `User`, not an App or another bot (#5627)."""
        timeline = self._read_timeline(
            renames_args(self._repo, number), number, f"#{number} timeline"
        )
        self._require_whole(len(timeline.nodes), timeline.total_count, f"#{number} renames")
        newest = max(timeline.nodes, key=lambda node: node.created_at, default=None)
        if newest is None:
            return None
        return TitleRename(at=newest.created_at, by_person=newest.actor_type == "User")

    def label_issue(self, number: int, label: str) -> None:
        """Add `label` to issue or pull request `number`; GitHub keeps its other labels."""
        self._write(label_args(self._repo, number, label), f"label #{number} {label}")
        kept = (self._all or {}).get(number)
        if kept is not None and label not in kept.labels:
            self._all = (self._all or {}) | {
                number: kept.model_copy(update={"labels": (*kept.labels, label)})
            }
        cached = self._cached_issue(number)
        existing = cached.record if cached is not None else kept
        if existing is not None and label not in existing.labels:
            new_record = existing.model_copy(update={"labels": (*existing.labels, label)})
            self._remember_issue(
                CachedIssue(record=new_record, etag=None, checked_at=datetime.now(UTC))
            )

    def unlabel_issue(self, number: int, label: str) -> None:
        """Remove `label` from issue or pull request `number`; GitHub keeps its other labels."""
        self._write(unlabel_args(self._repo, number, label), f"unlabel #{number} {label}")
        kept = (self._all or {}).get(number)
        if kept is not None and label in kept.labels:
            self._all = (self._all or {}) | {
                number: kept.model_copy(
                    update={"labels": tuple(held for held in kept.labels if held != label)}
                )
            }
        cached = self._cached_issue(number)
        existing = cached.record if cached is not None else kept
        if existing is not None and label in existing.labels:
            new_record = existing.model_copy(
                update={"labels": tuple(held for held in existing.labels if held != label)}
            )
            self._remember_issue(
                CachedIssue(record=new_record, etag=None, checked_at=datetime.now(UTC))
            )

    def evidence_holds(self, evidence: Evidence) -> bool:
        """Whether GitHub confirms the evidence. The value is one path segment of its endpoint,
        so no value reaches another resource; a commit GitHub cannot resolve answers 422."""
        if evidence.kind is EvidenceKind.ADVISORY:
            return (
                self._read_or_none(advisory_args(evidence.value), _ANY_OBJECT, "advisory")
                is not None
            )
        if evidence.kind is EvidenceKind.FAILED_RUN:
            run = self._read_or_none(
                workflow_run_args(self._repo, evidence.value), _WORKFLOW_RUN, "run"
            )
            return run is not None and run.conclusion == "failure"
        commit = self._read_or_none(
            commit_args(self._repo, evidence.value),
            _ANY_OBJECT,
            "commit",
            absent=(HTTPStatus.NOT_FOUND, HTTPStatus.UNPROCESSABLE_ENTITY),
        )
        return commit is not None

    def repository_file(
        self, path: str, *, ref: str | None = None, repository: str | None = None
    ) -> str:
        """The raw text of `path` on `ref` through the contents API, raising when it cannot be
        read: of this repository, or of `repository` when it is given (#4672)."""
        return self._contents(path, ref, repository)[0]

    def repository_files(self, directory: str, *, ref: str | None = None) -> list[str]:
        """The sorted paths of the files directly in `directory` on `ref`, from the same contents
        request: GitHub answers a directory with a JSON array of its entries (#3505). A directory
        that is not there raises as a missing file does, and a path that is a file is malformed."""
        text, where = self._contents(directory, ref)
        entries = self._validate(text, _DIRECTORY, where)
        return sorted(entry.path for entry in entries if entry.type == _FILE_ENTRY)

    def repository_file_texts(
        self, directory: str, *, wanted: Callable[[str], bool]
    ) -> dict[str, str]:
        """The text of each file directly in `directory` on the default branch whose path is
        `wanted`, in the order of their paths, from one GraphQL request (#11445). A wanted file
        whose text the answer does not hold whole is read from the contents. A directory that is not
        there raises as a missing file does, and a path that is a file is malformed."""
        what = f"the files of {directory}"
        tree = self._read(file_texts_args(self._repo, directory), _FILE_TEXTS, what).tree
        if tree is None:
            raise GitHubFileNotFoundError(
                f"{self._repo} has no {directory} at the default branch.",
                operation="roadmap.read",
                details={"repo": self._repo, "path": directory},
            )
        return {
            entry.path: self.repository_file(entry.path)
            if entry.text is None or entry.truncated
            else entry.text
            for entry in sorted(tree.entries, key=lambda entry: entry.path)
            if entry.type == _BLOB_ENTRY and wanted(entry.path)
        }

    def repository_directories(self, directory: str, *, ref: str | None = None) -> list[str]:
        """The sorted paths of the folders directly in `directory` on `ref`, from the same contents
        request as `repository_files` (#8471). A directory that is not there raises as a missing
        file does, and a path that is a file is malformed."""
        text, where = self._contents(directory, ref)
        entries = self._validate(text, _DIRECTORY, where)
        return sorted(entry.path for entry in entries if entry.type == _DIR_ENTRY)

    def _contents(
        self, path: str, ref: str | None, repository: str | None = None
    ) -> tuple[str, str]:
        """The raw answer of the contents request for `path` on `ref`, and where it was read. The
        request is for this repository, or for `repository` when it is given."""
        repo = repository or self._repo
        if repository is not None and not is_repository_name(repository):
            raise GitHubOperationError(
                f"{repo[:80]} is not a repository name.",
                operation="roadmap.read",
                details={"name": repo},
            )
        args = repository_file_args(repo, path, ref=ref)
        proc = self._run(args)
        where = f"{path} at {ref or 'the default branch'}"
        if proc.returncode == 0:
            return proc.stdout or "", where
        if gh_http_status(proc.stderr or "") == HTTPStatus.NOT_FOUND:
            raise GitHubFileNotFoundError(
                f"{repo} has no {where}.",
                operation="roadmap.read",
                details={"repo": repo, "path": path},
            )
        raise self._failure(proc, args, f"read {where}", "roadmap.read")

    def repository_is_private(self) -> bool:
        """Whether the repository is private."""
        return self._read(
            is_private_args(self._repo), _IS_PRIVATE, f"{self._repo} visibility"
        ).is_private

    def repository_facts(self, full_name: str) -> RepositoryFacts | None:
        """The facts of the repository `full_name`: one read of the repository, and one of its
        latest release when it exists. None when GitHub has no such repository (#2650). A name
        that is not `owner/name` is refused before any request."""
        if not is_repository_name(full_name):
            raise GitHubOperationError(
                f"{full_name[:80]} is not a repository name.",
                operation="roadmap.read",
                details={"name": full_name},
            )
        repository = self._read_or_none(
            repository_args(full_name), _REPOSITORY_PAYLOAD, f"the repository {full_name}"
        )
        if repository is None:
            return None
        release = self._read_or_none(
            latest_release_args(full_name), _RELEASE, f"the latest release of {full_name}"
        )
        return RepositoryFacts(
            full_name=repository.full_name,
            url=repository.html_url,
            license=repository.license,
            archived=repository.archived,
            pushed_at=repository.pushed_at,
            stars=repository.stargazers_count,
            latest_release=release.tag_name if release else None,
            released_at=release.published_at if release else None,
        )

    def dependency_purls(self) -> list[str]:
        """The package URL of each package of the SBOM of the repository: one read of the export
        of the dependency graph, which GitHub answers with 404 when the graph is off (#4661)."""
        sbom = self._read_or_none(sbom_args(self._repo), _SBOM, "the SBOM of the dependency graph")
        if sbom is None:
            return []
        return [
            ref.reference_locator
            for package in sbom.packages
            for ref in package.external_refs
            if ref.reference_type == _PURL_REFERENCE
        ]

    def issues_with_comment_phrase(self, phrase: str) -> frozenset[int]:
        """The numbers of the issues of the repository, open or closed, whose comment holds
        `phrase`, from the GitHub issue search of the comments (`in:comments`): one request for each
        page of 100 issues, through the session that the search quota paces. A page that GitHub
        marks incomplete or a search with more results than it returns raises `GitHubUnreadError`
        (#12369)."""
        hits = search_issue_hits(self._search_session(), self._repo, phrase, field="comments")
        return frozenset(hit.number for hit in hits)

    def search_code(self, query: str, *, limit: int) -> list[CodeSearchHit]:
        """At most `limit` files that GitHub's code search finds for `query`: one request of
        `search/code` through the GitHub session, which paces it on the code search quota
        (#4672). The token can read private repositories, so a file of one is left out."""
        found = self._search(code_search_path(query, limit), _CODE_HIT, "code search", limit)
        return [
            CodeSearchHit(repository=hit.repository, path=hit.path)
            for hit in found
            if not hit.private
        ]

    def search_repositories(self, query: str, *, limit: int) -> list[ReferenceFacts]:
        """At most `limit` repositories that GitHub's repository search finds for `query`: one
        request of `search/repositories` through the GitHub session, which paces it on the search
        quota (#4672)."""
        found = self._search(
            repository_search_path(query, limit), _FOUND_REPOSITORY, "repository search", limit
        )
        return [repository.facts() for repository in found]

    def _search[EntryT](
        self, path: str, adapter: TypeAdapter[EntryT], what: str, limit: int
    ) -> list[EntryT]:
        """The first `limit` results of the search at `path`: one request of one page. GitHub can
        answer with fewer results than the page asks for and still link a next page, and the read
        does not follow that link, so one search is one request. An answer that holds no list of
        results raises."""
        if limit < 1:
            return []
        answer = self._search_session().rest("GET", path)
        results = answer.get(_SEARCH_ITEMS) if isinstance(answer, Mapping) else None
        if not isinstance(results, list):
            raise GitHubOperationError(
                f"GitHub returned malformed {what} for {self._repo}.",
                operation="roadmap.read",
                details={"repo": self._repo, "path": path},
            )
        return [self._validate_entry(entry, adapter, what) for entry in results[:limit]]

    def _search_session(self) -> SearchSession:
        """The session that sends a search: the store's when it can send one request, else the
        process's."""
        session = self._session
        return session if isinstance(session, SearchSession) else get_github_session()

    def reference_facts(self, full_name: str) -> ReferenceFacts | None:
        """The facts of the repository `full_name` for the reference step, in one GraphQL read:
        the license, the stars, the last push, whether it is archived or a fork, the commit at the
        head of the default branch and whether the head holds tests. None when GitHub has no such
        repository (#4672). A name that is not `owner/name` is refused before any request."""
        if not is_repository_name(full_name):
            raise GitHubOperationError(
                f"{full_name[:80]} is not a repository name.",
                operation="roadmap.read",
                details={"name": full_name},
            )
        args = reference_facts_args(full_name)
        proc = self._run(args)
        what = f"the reference facts of {full_name}"
        if proc.returncode == 0:
            answer = self._validate(proc.stdout or "", _REFERENCE_FACTS, what)
            return answer.repository.facts() if answer.repository else None
        # GitHub answers a repository that does not exist with `repository: null` and an error,
        # and gh then exits with a failure.
        try:
            answer = _REFERENCE_FACTS.validate_json(proc.stdout or "")
        except MalformedPayloadError:
            raise self._failure(proc, args, f"read {what}", "roadmap.read") from None
        if answer.repository is None:
            return None
        raise self._failure(proc, args, f"read {what}", "roadmap.read")

    # ── Writes ──

    def _require_issue(self, number: int, operation: str) -> _IssuePayload:
        """Issue `number` as GitHub holds it now, raising when it is a pull request or no issue
        of this repository."""
        found = self._read_issue(number, f"issue #{number}")
        if found is None or found.pull_request is not None:
            raise self._not_an_issue(number, operation)
        return found

    def _not_an_issue(self, number: int, operation: str) -> GitHubNotAnIssueError:
        """The one error of a number that is no issue of this repository: a row that works on
        many items catches this class, leaves the item out and goes on (#7337)."""
        return GitHubNotAnIssueError(self._repo, number, operation=operation)

    def _read_body_edits(self, number: int) -> list[_BodyEditPayload]:
        """Read the newest body edits of issue `number` via GraphQL `userContentEdits` (#9783)."""
        payload = self._read(
            body_edits_args(self._repo, number),
            _BODY_EDITS,
            f"issue #{number} body edits",
        )
        return [node for node in payload.nodes if node is not None]

    def _recover_lost_body_edit(
        self,
        number: int,
        *,
        written: str,
        before_raw_body: str,
        before_updated_at: datetime | None,
        lost_edit_count: int,
        is_text_write: bool,
        method: str,
    ) -> tuple[str, dict[str, Any]] | None:
        """Detect a body edit overwritten by `PATCH`; return `(body, held)` to retry once, or
        raise `RoadmapEditLostError` on a text write or a second loss (#9783)."""
        lost = _find_lost_body_edit(
            self._read_body_edits(number),
            number=number,
            written=written,
            before_raw_body=before_raw_body,
            before_updated_at=before_updated_at,
        )
        if lost is None or lost.diff is None:
            return None
        emit(ROADMAP_RECORD_LOST_EDIT_TOTAL, 1)
        if is_text_write or lost_edit_count + 1 >= 2:
            raise RoadmapEditLostError(
                f"Issue #{number} body changed while writing ({method})",
                operation=f"roadmap.{method}",
                details={"number": number, "repo": self._repo},
            )
        return split_record(lost.diff, issue=f"#{number}")

    def _edit_issue(
        self,
        issue: _IssuePayload,
        *,
        changes: Mapping[Any, str | int | None],
        labels: Sequence[str] | None = None,
        text: str | None = None,
        method: str = "set_marks",
        item: Item | None = None,
        lock_guard: RecordLockGuard | None = None,
    ) -> None:
        """One `PATCH` of `issue`: `labels` when given, and its body with the record block it
        holds, `changes` made. After each `PATCH`, reads `userContentEdits` to recover a body
        edit by another actor between `GET` and `PATCH` once (or raise `RoadmapEditLostError`
        on a `text=` write or a second loss, #9783). A lost mark is verified by read-back and
        repaired up to 2 times. A block that was written for another issue is replaced
        (`record_block`, #7347). A `text` for `item` replaces only the body that `item` was read
        with (`require_same_body`, #11968)."""
        body, held = issue.split()
        if item is not None:
            _compare_with_read(
                item, body, replaces_text=text is not None, operation=f"roadmap.{method}"
            )

        normalized_changes = {
            str(key): (
                int(value)
                if str(key) == ImplementRecordKey.REPAIR_ROUNDS.value
                and value is not None
                and str(value).isdigit()
                else value
            )
            for key, value in changes.items()
        }

        attempt = 0
        lost_edit_count = 0
        current_held = held
        current_body = body if text is None else text
        before_raw_body = issue.body or ""
        before_updated_at = issue.updated_at
        while True:
            block = record_block(current_held, changes, number=issue.number)
            written = with_record(current_body, block)
            if lock_guard is not None:
                lock_guard.check_owned()
            patched = self._send_edit(issue.number, issue_edit(labels=labels, body=written))
            attempt += 1

            recovered = self._recover_lost_body_edit(
                issue.number,
                written=written,
                before_raw_body=before_raw_body,
                before_updated_at=before_updated_at,
                lost_edit_count=lost_edit_count,
                is_text_write=text is not None,
                method=method,
            )
            if recovered is not None:
                lost_edit_count += 1
                current_body, current_held = recovered
                before_raw_body = written
                before_updated_at = patched.updated_at
                continue

            if not normalized_changes:
                break

            read_back = self._require_issue(issue.number, f"roadmap.{method}.verify")
            back_body, back_held = read_back.split()

            # The written body holds the close of a block that the body left open (#6729).
            if back_body != closed_body(current_body):
                emit(ROADMAP_RECORD_LOST_EDIT_TOTAL, 1)
                current_body = back_body

            missing_marks = [
                key
                for key, expected in normalized_changes.items()
                if back_held.get(key) != expected
            ]
            if not missing_marks:
                break

            if attempt >= 3:
                first_lost = missing_marks[0]
                raise RoadmapRecordMarkLostError(
                    f"Issue #{issue.number} lost record mark {first_lost!r} after 2 rewrites",
                    operation=f"roadmap.{method}",
                    details={"number": issue.number, "mark": first_lost, "repo": self._repo},
                )

            for lost_mark in missing_marks:
                emit(ROADMAP_RECORD_REPAIRS_TOTAL, 1, {"method": method, "mark": lost_mark})
                logger.warning(
                    "Repaired lost job record mark %r on item #%d in %s",
                    lost_mark,
                    issue.number,
                    method,
                )
            current_held = back_held
            before_raw_body = read_back.body or ""
            before_updated_at = read_back.updated_at

    def _send_edit(self, number: int, stdin: str) -> _IssuePayload:
        """Send one `PATCH` of issue `number`, keeping and returning the issue GitHub returns. An
        answer that names another issue is not kept, and fails the write (`_answered`)."""
        written = self._write(
            issue_edit_args(self._repo, number), f"write issue #{number}", input=stdin
        )
        answer = self._validate(written, _ISSUE, f"issue #{number} after it was written")
        if self._answered(number, answer) is None:
            raise self._not_an_issue(number, "roadmap.write")
        self._kept(answer)
        return answer

    def _kept(self, issue: _IssuePayload) -> IssueRecord:
        """The issue as a record, kept in the listing of every issue when the store holds it."""
        record = issue.record()
        if self._all is not None:
            self._all = self._all | {record.number: record}
        self._remember_issue(CachedIssue(record=record, etag=None, checked_at=datetime.now(UTC)))
        return record

    def _write(
        self,
        args: list[str],
        action: str,
        *,
        input: str | None = None,
        permission: str | None = None,
    ) -> str:
        proc = self._run(args, input=input)
        if proc.returncode != 0:
            raise self._failure(proc, args, action, "roadmap.write", permission=permission)
        return proc.stdout or ""

    # ── Reads ──

    def _every_issue(self) -> list[IssueRecord]:
        """Every issue and pull request, read the first time the store needs them: the whole
        listing, or the store's snapshot, the open issues and the issues changed since it
        (#4448)."""
        if self._all is None:
            if self._incremental is None:
                self._all = {issue.number: issue for issue in self._read_issues(FULL_LISTING)}
                from devops_cli.roadmap.stores.item_read_model import write_listing_read_model

                write_listing_read_model(self._repo, self._all.values())
            else:
                self._all = self._incremental.read(self._repo, self._read_issues)
        return list(self._all.values())

    def _read_issue(self, number: int, what: str) -> _IssuePayload | None:
        """The issue or the pull request numbered `number` as GitHub holds it now, from one read
        of the issues endpoint, or None when the repository holds none (`_answered`). GitHub says
        so with a status of `NO_ISSUE_STATUSES`, or with the payload of another issue."""
        args = issue_args(self._repo, number)
        proc = self._run(args)
        if proc.returncode == 0:
            return self._answered(number, self._validate(proc.stdout or "", _ISSUE, what))
        status = gh_http_status(proc.stderr or "")
        if status not in NO_ISSUE_STATUSES:
            raise self._failure(proc, args, f"read {what}", "roadmap.read")
        self._gone(number, status=status)
        return None

    def _answered(self, number: int, found: _IssuePayload | None) -> _IssuePayload | None:
        """`found`, the answer of a request of number `number`, when it is that issue or pull
        request of this repository, else None.

        A read of an issue by its number can answer with another issue: GitHub redirects the read
        of an issue that was transferred to another repository, and the answer then holds the
        number and the repository of the issue at its new place (#7331). An answer that names
        another issue (`_is_requested`) is no issue of this repository, as a missing one is. For
        both, the store drops what it holds of the number (`_gone`)."""
        if found is not None and self._is_requested(number, found.number, found.repository):
            return found
        self._gone(number, found)
        return None

    def _is_requested(self, number: int, answered: int, named: RepoRef | None) -> bool:
        """Whether an answer is the answer for number `number` of this repository, by the one
        comparison of `issue_answer.answers_request`. An answer with the number and another
        repository name is taken only when GitHub gives this repository that name now."""
        return answers_request(
            self._repo, number, answered=answered, named=named, current=self._name
        )

    def _full_name(self) -> str | None:
        """The name that GitHub gives this repository now, from one read of `repos/<name>`, which
        GitHub redirects for a renamed repository. None when GitHub gives no repository for the
        name, or when `gh` does not follow the redirect."""
        found = self._read_or_none(
            repository_args(self._repo),
            _REPOSITORY_NAME,
            f"the repository {self._repo}",
            absent=(HTTPStatus.NOT_FOUND, HTTPStatus.MOVED_PERMANENTLY),
        )
        return None if found is None else found.full_name

    def _gone(
        self, number: int, answer: _IssuePayload | None = None, *, status: int | None = None
    ) -> None:
        """Drop what the store holds of number `number`, which is no issue and no pull request
        of this repository now: its record in the listing of the store and in the later reads of
        that listing, so no row selects it again, and its entry in the brain. The read of the
        changes of a listing does not show an issue that left the repository.

        The store logs the number one time in its life: when its listing held the record, when
        `answer`, the payload of another issue, came for it, when `status` is 301 or 410, which
        say that the number was an issue, and when the store read no listing. So a Job that
        leaves out the change folder of such a number says so. The one case with no line is a
        404 for a number that the listing of the store does not hold: a number that is no issue
        and that no lane lists. The line names the place of the answer, its repository and its
        number, which `RepoRef` and the payload model validate, and no other field of it
        (#7337). A row that leaves the item out logs nothing more."""
        listed = self._all is not None and number in self._all
        told = listed or answer is not None or self._all is None or status in _WAS_AN_ISSUE
        if told and number not in self._left:
            self._left.add(number)
            place = "" if answer is None else _place_of(answer)
            logger.warning(
                "#%d is no issue of %s now%s. The store leaves it out.",
                number,
                self._repo,
                f": GitHub answers with {place}" if place else "",
            )
        if self._all is not None and listed:
            self._all = {held: record for held, record in self._all.items() if held != number}
        if self._incremental is not None:
            self._incremental.drop(self._repo, number)
        self._forget_issue(number)

    def _listing_below[EntryT](
        self, number: int, endpoint: str, adapter: TypeAdapter[EntryT], what: str
    ) -> list[EntryT]:
        """Every entry of the listing `endpoint` below issue or pull request `number`.

        GitHub answers such a listing with 404 for a transferred issue and with 410 for a deleted
        one, and a redirect that is not followed ends with 301 (`NO_ISSUE_STATUSES`). The answer
        does not prove why. So the store then reads the issue by its number. When that read gives
        no issue of this repository, the store has dropped the record (`_gone`), and the call
        raises `GitHubNotAnIssueError`. Else the error of the listing is raised again (#7337)."""
        try:
            return self._listing(endpoint, adapter, what)
        except GitHubOperationError as failed:
            if says_no_issue(failed) and self._read_issue(number, f"issue #{number}") is None:
                raise self._not_an_issue(number, "roadmap.read") from failed
            raise

    def _read_or_none[PayloadT](
        self,
        args: list[str],
        adapter: TypeAdapter[PayloadT],
        what: str,
        *,
        absent: Collection[HTTPStatus] = (HTTPStatus.NOT_FOUND,),
    ) -> PayloadT | None:
        """Read one REST resource, or None when GitHub answers with an `absent` status (404);
        any other failure raises."""
        proc = self._run(args)
        if proc.returncode == 0:
            return self._validate(proc.stdout or "", adapter, what)
        if gh_http_status(proc.stderr or "") in absent:
            return None
        raise self._failure(proc, args, f"read {what}", "roadmap.read")

    def _read_issues(self, query: str) -> list[IssueRecord]:
        issues = self._listing(issues_endpoint(self._repo, query), _ISSUE, "issues")
        return [issue.record() for issue in issues]

    def _listing[EntryT](
        self,
        endpoint: str,
        adapter: TypeAdapter[EntryT],
        what: str,
        *,
        ends: Callable[[EntryT], bool] | None = None,
    ) -> list[EntryT]:
        """Every entry of the REST listing `endpoint`, read through the GitHub session. With
        `ends`, the read stops at the first entry `ends` holds for and requests no later page: a
        listing read newest first ends at the first entry older than the time it reads from
        (#1360).

        The session follows each page's `Link: rel="next"` and raises on a failed page, a page
        that holds no list and a listing past its page cap, so the listing is never taken as
        whole when it is not; an entry that is not the shape `adapter` reads raises here.
        """
        listing: list[EntryT] = []
        for found in self._listing_session().paginate(listing_path(endpoint)):
            entry = self._validate_entry(found, adapter, what)
            listing.append(entry)
            if ends is not None and ends(entry):
                break
        return listing

    def _listing_session(self) -> ListingSession:
        """The session the REST listings are read through: the store's, else the process's."""
        return get_github_session() if self._session is None else self._session

    def _validate_entry[EntryT](
        self, found: Any, adapter: TypeAdapter[EntryT], what: str
    ) -> EntryT:
        try:
            return adapter.validate_python(found)
        except MalformedPayloadError as exc:
            raise GitHubOperationError(
                f"GitHub returned malformed {what} for {self._repo}.",
                operation="roadmap.read",
                details={"repo": self._repo, "error": str(exc)},
            ) from exc

    def _read[PayloadT](
        self, args: list[str], adapter: TypeAdapter[PayloadT], what: str
    ) -> PayloadT:
        proc = self._run(args)
        if proc.returncode != 0:
            raise self._failure(proc, args, f"read {what}", "roadmap.read")
        return self._validate(proc.stdout or "", adapter, what)

    def _validate[PayloadT](self, text: str, adapter: TypeAdapter[PayloadT], what: str) -> PayloadT:
        try:
            return adapter.validate_json(text)
        except MalformedPayloadError as exc:
            raise GitHubOperationError(
                f"GitHub returned malformed {what} for {self._repo}.",
                operation="roadmap.read",
                details={"repo": self._repo, "error": str(exc)},
            ) from exc

    def _require_whole(self, received: int, total: int, what: str) -> None:
        if received < total:
            raise GitHubOperationError(
                f"Read {received} of {total} {what}, so the read is incomplete.",
                operation="roadmap.read",
                details={"repo": self._repo, "received": received, "total": total},
            )

    def _run(self, args: list[str], input: str | None = None) -> subprocess.CompletedProcess[str]:
        return self._runner(args, input=input, check=False, quiet=True)

    def _failure(
        self,
        proc: subprocess.CompletedProcess[str],
        args: Sequence[str],
        action: str,
        operation: str,
        *,
        permission: str | None = None,
    ) -> GitHubOperationError:
        """The error for a failed gh command: the class the gh classifier names from gh's
        stderr, such as `GitHubRateLimitError`, else a failure to do `action` that names the gh
        command, its exit code and its stderr. gh's stdout holds GitHub's answer, possibly
        partial data with item titles, and is never classified."""
        classified = classify_gh_failure(
            proc.stderr or "", exit_code=proc.returncode, operation=operation
        )
        if classified is not None:
            return classified
        stderr = (proc.stderr or "").strip()
        if permission is not None and is_gh_refused_by_token(stderr):
            return GitHubScopeError(
                f"The GitHub token lacks `{permission}` to {action} in {self._repo} ({stderr[:256]}).",
                operation=operation,
                details={
                    "repo": self._repo,
                    "permission": permission,
                    "status": gh_http_status(stderr),
                    "exit_code": proc.returncode,
                },
            )
        message = (
            f"Could not {action} in {self._repo} (exit {proc.returncode}): "
            f"{gh_command_name(args)}; stderr: {stderr[:256] or '(empty)'}"
        )
        details = {"repo": self._repo, "exit_code": proc.returncode}
        if is_gh_unread(stderr):
            return GitHubUnreadError(message, operation=operation, details=details, is_outage=True)
        return GitHubOperationError(message, operation=operation, details=details)


__all__ = [
    "GhRunner",
    "GitHubRoadmapStore",
    "ListingSession",
    "add_blocked_by_args",
    "add_sub_issue_args",
    "advisory_args",
    "body_edits_args",
    "branches_endpoint",
    "closed_pulls_endpoint",
    "closures_args",
    "comment_args",
    "comment_edit_args",
    "comments_endpoint",
    "commit_args",
    "create_issue_args",
    "delete_branch_args",
    "file_texts_args",
    "is_private_args",
    "issue_args",
    "issue_edit",
    "issue_edit_args",
    "issue_events_endpoint",
    "issues_endpoint",
    "label_args",
    "listing_path",
    "milestone_edit_args",
    "milestones_endpoint",
    "newest_issues_path",
    "path_commits_args",
    "repository_comments_endpoint",
    "repository_file_args",
    "repository_issue_events_endpoint",
    "repository_query_args",
    "sbom_args",
    "workflow_run_args",
]
