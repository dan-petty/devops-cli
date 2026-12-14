"""Typed webhook payloads: the fields the Service reads, validated after the delivery's signature."""

from __future__ import annotations

from datetime import datetime
from typing import Final

from pydantic import BaseModel, ConfigDict

# The event of an issue, and its actions after which the issue is no issue of the repository:
# GitHub sends `transferred` when "an issue was transferred to another repository" and `deleted`
# when "an issue was deleted" (webhook events and payloads, event `issues`). Both payloads hold
# `issue` and `repository`, and the Service reads no other field of them.
_ISSUES_EVENT: Final = "issues"
_ISSUE_LEFT_ACTIONS: Final = frozenset({"transferred", "deleted"})


def issue_left(event: str, action: str | None) -> bool:
    """Whether a delivery of `event` with `action` says that its issue left the repository: a
    person transferred the issue to another repository or deleted it (#7337)."""
    return event == _ISSUES_EVENT and action in _ISSUE_LEFT_ACTIONS


class WebhookRepository(BaseModel):
    """The repository a GitHub event is about. `private` is the visibility that GitHub gives in
    each delivery: true for a private and for an internal repository. It is None for a payload
    that does not carry it."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    full_name: str
    private: bool | None = None
    default_branch: str | None = None


class WebhookSender(BaseModel):
    """The account whose action caused a GitHub event."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    login: str


class WebhookLabel(BaseModel):
    """A label of the issue an issue event is about."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    name: str


class WebhookComment(BaseModel):
    """The comment an `issue_comment` event is about: its body, the commenter's relation to the
    repository as GitHub gives it (`OWNER`, `MEMBER`, `COLLABORATOR`, `NONE` and others) and the
    time it was made. A refusal reads the association and a scoped update reads the body."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    body: str
    author_association: str
    created_at: datetime


class WebhookPullRequestHead(BaseModel):
    """The head commit and ref of a pull request."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    sha: str | None = None
    ref: str | None = None


class WebhookPullRequest(BaseModel):
    """A pull request that an event is about (#6630)."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    number: int | None = None
    title: str = ""
    state: str | None = None
    draft: bool = False
    merged: bool | None = None
    merge_commit_sha: str | None = None
    head: WebhookPullRequestHead | None = None
    labels: tuple[WebhookLabel, ...] = ()
    updated_at: datetime | None = None


class WebhookIssue(BaseModel):
    """The issue an issue event is about. `labels` and `state_reason` serve the count of closed
    roadmap items (#4580). `pull_request` marks the issue of a comment that is on a pull request,
    which GitHub reports as an issue event (#4415)."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    number: int | None = None
    title: str = ""
    body: str = ""
    state: str = "open"
    labels: tuple[WebhookLabel, ...] = ()
    state_reason: str | None = None
    pull_request: WebhookPullRequest | None = None
    updated_at: datetime | None = None


class WebhookCheckSuite(BaseModel):
    """The check suite a check suite event is about. Its `pull_requests` names the pull requests
    whose head the suite checked, so a delivery reads the numbers with no further request."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    pull_requests: tuple[WebhookPullRequest, ...] = ()


class WebhookInstallation(BaseModel):
    """The GitHub App installation named on an App webhook payload (#5327)."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    id: int


class WebhookRelease(BaseModel):
    """The release a release event is about: its tag, the page a person reads, the notes that link
    the closed issues and the flags that a refusal reads. A draft carries no publication time."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    tag_name: str
    html_url: str
    body: str | None = None
    draft: bool = False
    prerelease: bool = False
    published_at: datetime | None = None


class WebhookCommit(BaseModel):
    """Changed file paths inside one commit of a GitHub `push` delivery (#5159)."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    id: str = ""
    added: tuple[str, ...] = ()
    modified: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()


class GitHubWebhookPayload(BaseModel):
    """What every GitHub event carries that the Service reads. The rest of a payload differs by
    event and is ignored. An event has no `action` when GitHub gives it none (a `ping`, a `push`),
    and no `sender` when GitHub names no account."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    action: str | None = None
    installation: WebhookInstallation | None = None
    ref: str | None = None
    repository: WebhookRepository | None = None
    sender: WebhookSender | None = None
    issue: WebhookIssue | None = None
    label: WebhookLabel | None = None
    pull_request: WebhookPullRequest | None = None
    check_suite: WebhookCheckSuite | None = None
    comment: WebhookComment | None = None
    release: WebhookRelease | None = None
    commits: tuple[WebhookCommit, ...] = ()

    @property
    def changed_paths(self) -> tuple[str, ...]:
        """All file paths added, modified, or removed across commits in this push delivery."""
        paths: list[str] = []
        seen: set[str] = set()
        for commit in self.commits:
            for rel in (*commit.added, *commit.modified, *commit.removed):
                if rel not in seen:
                    seen.add(rel)
                    paths.append(rel)
        return tuple(paths)

    @property
    def says_issue_left(self) -> bool:
        """Whether this is the payload of an `issues` delivery that says that its issue left the
        repository (`issue_left`), for a reader that has no event name: it holds an issue and no
        comment, and its action is `transferred` or `deleted`. The delivery of a deleted comment
        holds its comment."""
        return (
            self.issue is not None and self.comment is None and self.action in _ISSUE_LEFT_ACTIONS
        )

    @property
    def delivery_numbers(self) -> tuple[int, ...]:
        """The numbers of the pull requests that a delivery names, or the number of its issue. An
        event that names no number gives an empty tuple."""
        if self.issue is not None and self.issue.number is not None:
            return (self.issue.number,)
        if self.pull_request is not None and self.pull_request.number is not None:
            return (self.pull_request.number,)
        if self.check_suite is not None:
            return tuple(
                pull.number for pull in self.check_suite.pull_requests if pull.number is not None
            )
        return ()
