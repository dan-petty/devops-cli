"""The typed GitHub calls devops-cli makes through the GitHub session, and the gh label client."""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from functools import partial
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, Final, Literal, NamedTuple, Protocol
from urllib.parse import quote, urlencode

from pydantic import (
    AliasChoices,
    AliasPath,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
)

from devops_cli.config.constants import (
    CONST_GH_API_GRAPHQL_ENDPOINT,
    CONST_GH_CLI,
    CONST_GITHUB_COMPARE_FILES_LIMIT,
    CONST_GITHUB_DIFF_MEDIA_TYPE,
    CONST_GITHUB_SEARCH_MAX_RESULTS,
    CONST_MAX_ERROR_DETAIL_LENGTH,
)
from devops_cli.config.defaults import (
    DEFAULT_CI_JOB_TIME_MAX_RUNS,
    DEFAULT_GH_API_PAGINATE_TIMEOUT_SECONDS,
    DEFAULT_GH_LABEL_LIST_LIMIT,
    DEFAULT_GH_REST_PER_PAGE,
    DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
)
from devops_cli.exceptions.git import (
    GitHubNotAnIssueError,
    GitHubNotFoundError,
    GitHubOperationError,
    GitHubUnreadError,
    GitHubWorkflowNotFoundError,
)
from devops_cli.github.error_classifier import classify_gh_failure
from devops_cli.github.issue_answer import (
    CurrentName,
    answered_repository,
    answers_request,
    says_no_issue,
)
from devops_cli.github.rate_limiter import (
    _extract_graphql_ratelimit_json,
    identity_rate_limiter,
    run_gh,
)
from devops_cli.github.repo_ref import RepoRef

if TYPE_CHECKING:
    from devops_cli.github.session import GitHubSession


class RepoInfo(BaseModel):
    name: str
    full_name: str
    ssh_url: str
    clone_url: str
    private: bool
    fork: bool
    archived: bool


class CommitRef(BaseModel):
    """One side of a pull request: a commit, the branch it is on and the repository that holds it.

    `repository` is the repository's full name, or None when GitHub reports the repository as
    null, which it does for the head of a pull request whose fork was deleted.
    """

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    sha: str
    ref: str
    repository: str | None = Field(default=None, validation_alias=AliasPath("repo", "full_name"))


class PullRequest(BaseModel):
    """The fields of a pull request that devops-cli reads. `merged` says whether it merged, and
    `merge_commit_sha` is the commit it merged on, which GitHub also gives for an unmerged pull
    request as its test merge commit (#3447)."""

    title: str
    head: CommitRef
    base: CommitRef
    labels: tuple[str, ...] = ()
    merged: bool = False
    merge_commit_sha: str | None = None

    @field_validator("labels", mode="before")
    @classmethod
    def _turn_labels(cls, value: Any) -> tuple[str, ...]:
        return _extract_field_tuple(value, "name")


def _extract_field_tuple(value: Any, field_name: str) -> tuple[str, ...]:
    """Read a GitHub list of objects or strings into a tuple of `field_name` values."""
    if not value:
        return ()
    return tuple(item[field_name] if isinstance(item, dict) else str(item) for item in value)


def missing_pull_reviewers(
    candidates: Sequence[str], *, author: str = "", existing: Sequence[str] = ()
) -> tuple[str, ...]:
    """Return unique non-empty logins from `candidates` not matching `author` or `existing`."""
    skip = {name.strip().lower() for name in (author, *existing) if name and name.strip()}
    selected: list[str] = []
    for candidate in candidates:
        login = candidate.strip()
        key = login.lower()
        if not login or key in skip:
            continue
        skip.add(key)
        selected.append(login)
    return tuple(selected)


class OpenPullRequest(BaseModel):
    """The fields of an open pull request found by find_open_pull (#5020)."""

    number: int = 0
    title: str = ""
    body: str = ""
    draft: bool = False
    html_url: str = ""
    head: CommitRef = Field(default_factory=lambda: CommitRef(sha="", ref=""))
    base: CommitRef = Field(default_factory=lambda: CommitRef(sha="", ref=""))
    labels: tuple[str, ...] = ()
    # The login of the account that opened the pull request.
    author: str = Field(default="", validation_alias=AliasPath("user", "login"))

    @field_validator("labels", mode="before")
    @classmethod
    def _turn_labels(cls, value: Any) -> tuple[str, ...]:
        return _extract_field_tuple(value, "name")

    @field_validator("body", mode="before")
    @classmethod
    def _turn_null_body(cls, value: Any) -> str:
        """GitHub gives the body as null when the pull request holds no body."""
        return "" if value is None else str(value)


class PullStatus(BaseModel):
    """Whether a pull request is open, a draft, or merged (#2665), the commit of its head
    (#2865), the labels it holds (#3264), its title and body (#3395), and when it closed
    (#3503). `head_sha` is empty when GitHub names no head, and `closed_at` is None for a pull
    request that is open. `mergeable` and `mergeable_state` are GitHub's merge state, and
    `base_ref` and `default_branch` are the branch it merges into and the default branch of
    that repository (#4027). `node_id` is the GraphQL node id of the pull request, and
    `auto_merge` says whether an actor armed auto-merge on it (#8585)."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    state: str
    draft: bool = False
    merged: bool = False
    title: str = ""
    body: str = ""
    head_sha: str = Field(default="", validation_alias=AliasPath("head", "sha"))
    head_ref: str = Field(default="", validation_alias=AliasPath("head", "ref"))
    labels: tuple[str, ...] = ()
    closed_at: datetime | None = None
    mergeable: bool | None = None
    mergeable_state: str = ""
    base_ref: str = Field(default="", validation_alias=AliasPath("base", "ref"))
    default_branch: str = Field(
        default="", validation_alias=AliasPath("base", "repo", "default_branch")
    )
    author: str = Field(
        default="",
        validation_alias=AliasChoices(AliasPath("user", "login"), "author"),
    )
    author_association: str = ""
    head_repo: str | None = Field(
        default=None, validation_alias=AliasPath("head", "repo", "full_name")
    )
    base_repo: str | None = Field(
        default=None, validation_alias=AliasPath("base", "repo", "full_name")
    )
    node_id: str = Field(default="", validation_alias=AliasChoices("node_id", "id"))
    auto_merge: bool = False

    @field_validator("labels", mode="before")
    @classmethod
    def _turn_labels(cls, value: Any) -> tuple[str, ...]:
        return _extract_field_tuple(value, "name")

    @field_validator("body", mode="before")
    @classmethod
    def _turn_null_body(cls, value: Any) -> str:
        """GitHub gives the body as null when the pull request holds no body."""
        return "" if value is None else str(value)

    @field_validator("auto_merge", mode="before")
    @classmethod
    def _turn_auto_merge(cls, value: Any) -> bool:
        """GitHub gives the armed auto-merge as an object, or as null when it is not armed."""
        return value is not None and value is not False

    @property
    def is_cross_repository(self) -> bool:
        """Whether the pull request head comes from a fork or an unknown head repository."""
        if not self.base_repo:
            return bool(self.head_repo)
        if not self.head_repo:
            return True
        return self.head_repo.casefold() != self.base_repo.casefold()

    @property
    def is_open_draft(self) -> bool:
        """Whether the pull request is open and still a draft."""
        return self.state == "open" and self.draft


class PullRequestFile(BaseModel):
    """One file a pull request changes; `previous_filename` is set for a renamed file only."""

    filename: str
    status: str
    previous_filename: str | None = None
    additions: int = 0
    changes: int = 0


class PullRequestFilePatch(PullRequestFile):
    """One file returned by `pulls/{number}/files`, including its unified diff `patch`."""

    patch: str | None = None


class CommitPull(BaseModel):
    """A pull request that GitHub associates with a commit: whether it merged, and the commit it
    ended on. `merged_at` is None for a pull request that is open or was closed unmerged."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    number: int
    merged_at: str | None = None
    head_sha: str = Field(validation_alias=AliasPath("head", "sha"))
    head_ref: str = Field(default="", validation_alias=AliasPath("head", "ref"))


class CreatedPull(BaseModel):
    """A pull request that GitHub made: its number, the address of its page, the labels it
    holds (#3264), its author, and its requested reviewers."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    number: int
    html_url: str
    labels: tuple[str, ...] = ()
    author: str = Field(default="", validation_alias=AliasPath("user", "login"))
    requested_reviewers: tuple[str, ...] = ()

    @field_validator("labels", mode="before")
    @classmethod
    def _turn_labels(cls, value: Any) -> tuple[str, ...]:
        return _extract_field_tuple(value, "name")

    @field_validator("requested_reviewers", mode="before")
    @classmethod
    def _turn_requested_reviewers(cls, value: Any) -> tuple[str, ...]:
        return _extract_field_tuple(value, "login")


class IssueSearchHit(BaseModel):
    """One issue that an issue search found: its number, its state, why it was closed (None while
    it is open), timestamps when returned, its body, which GitHub gives as null when empty, and
    the logins of its assignees (#9613)."""

    number: int
    state: str
    state_reason: str | None = None
    body: str | None = None
    created_at: datetime | None = None
    closed_at: datetime | None = None
    assignees: tuple[str, ...] = ()

    @field_validator("assignees", mode="before")
    @classmethod
    def _turn_assignees(cls, value: Any) -> tuple[str, ...]:
        return _extract_field_tuple(value, "login")


class _IssueSearchPage(BaseModel):
    """A page of GitHub's issue search: the results of the whole search, whether the search timed
    out before it found them all, and this page's issues."""

    total_count: int
    incomplete_results: bool
    items: list[IssueSearchHit]


_ISSUE_READ: Final = "github_issue_read"


class _RepositoryName(BaseModel):
    """The name that `repos/<owner>/<name>` gives for the repository now."""

    full_name: str


class RepositoryFacts(BaseModel):
    """What one read of a repository gives that a caller needs: whether it is private and when
    GitHub made it (#10558)."""

    private: bool = False
    created_at: datetime | None = None


class IssueView(BaseModel):
    """One issue or pull request as the issues endpoint reads it (#3238): its state and title, its
    labels, its body (null when empty), how many comments it holds, and the `pull_request` object
    that only a pull request has, which carries the time it merged. `author_association` is the
    relation of the author to the repository as GitHub gives it, such as `OWNER` or `NONE`, and
    `author_login` is the login of the author. Each is None when GitHub gives none."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    number: int
    title: str
    state: str
    state_reason: str | None = None
    created_at: datetime | None = None
    body: str | None = None
    comments: int = 0
    labels: list[_LabelName] = Field(default_factory=list)
    pull_request: dict[str, Any] | None = None
    author_association: str | None = None
    author_login: str | None = Field(default=None, validation_alias=AliasPath("user", "login"))
    repository_url: str | None = None
    url: str | None = None
    html_url: str | None = None

    @property
    def label_names(self) -> list[str]:
        """The names of the labels."""
        return [label.name for label in self.labels]

    def answers(self, number: int, current: CurrentName) -> bool:
        """Whether this is the answer for number `number` of the repository of `current`, and not
        the issue at another place that GitHub gives for a transferred issue (`issue_answer`,
        #7337)."""
        named = answered_repository(
            repository_url=self.repository_url, url=self.url, html_url=self.html_url
        )
        return answers_request(
            current.repo, number, answered=self.number, named=named, current=current
        )

    @property
    def is_pull_request(self) -> bool:
        """Whether the item is a pull request."""
        return self.pull_request is not None

    @property
    def merged_at(self) -> str | None:
        """When the pull request merged, or None for an issue and for a pull request not merged."""
        merged = (self.pull_request or {}).get("merged_at")
        return merged if isinstance(merged, str) else None


class _LabelName(BaseModel):
    name: str


class CommentView(BaseModel):
    """One comment as the comment listing of an issue reads it: its text, the relation of its
    author to the repository as GitHub gives it, such as `COLLABORATOR` or `NONE`, and the login
    of its author. The relation and the login are None when GitHub gives none, as for a deleted
    account."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    body: str = ""
    author_association: str | None = None
    author_login: str | None = Field(default=None, validation_alias=AliasPath("user", "login"))
    created_at: datetime | None = None
    updated_at: datetime | None = None
    html_url: str | None = None


class IssueComment(BaseModel):
    """One comment on an issue or pull request: its ID, its text and the login of its author, which
    is empty when GitHub reports the author as null (a deleted account) (#3199). `html_url` is the
    page of the comment, None when GitHub gives none, as for a comment that a caller builds after
    its own post. `url` gives that page, as the store `IssueComment` does. Thus the job-comment
    writer reads a page from both records. The record does not keep the API address that GitHub
    sends as `url` (#9663)."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    id: int
    body: str = ""
    author: str = Field(default="", validation_alias=AliasPath("user", "login"))
    created_at: datetime | None = None
    updated_at: datetime | None = None
    html_url: str | None = None
    author_association: str | None = None

    @property
    def url(self) -> str | None:
        """The page of the comment, or None when GitHub gave none."""
        return self.html_url

    @property
    def author_login(self) -> str | None:
        """The login of the author, as the store `IssueComment` gives it."""
        return self.author or None


class PullReview(BaseModel):
    """One review of a pull request: its ID, its text and the login of its author, which is empty
    when GitHub reports the author as null (#5521)."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    id: int
    body: str = ""
    author: str = Field(default="", validation_alias=AliasPath("user", "login"))


class _IssueEvent(BaseModel):
    event: str
    commit_id: str | None = None
    created_at: datetime | None = None


type ItemState = Literal["open", "closed", "merged"]
"""The state of the items that a search finds. `closed` holds the merged pull requests too."""


class OpenItem(BaseModel):
    """One issue or pull request that a search found (#3238), with the relation of its author
    to the repository and the login of its author, as on `IssueView`."""

    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    number: int
    title: str
    state: str
    pull_request: dict[str, Any] | None = None
    author_association: str | None = None
    author_login: str | None = Field(default=None, validation_alias=AliasPath("user", "login"))

    @property
    def is_pull_request(self) -> bool:
        """Whether the item is a pull request."""
        return self.pull_request is not None


class _OpenItemPage(BaseModel):
    items: list[OpenItem]


class JobRunTime(BaseModel):
    """How long a check ran in one workflow run (#2699), and how long its jobs waited in the queue
    for a runner (#4634). The limit applies to `seconds` only."""

    run_id: int
    seconds: float
    queue_seconds: float = 0.0


# The conclusions of a job that ran to an end: it passed, failed, or hit its time limit. A skipped or
# cancelled job did not run its work, so its time says nothing of the job.
_JOB_ENDED_CONCLUSIONS = frozenset({"success", "failure", "timed_out"})


class _WorkflowRunRef(BaseModel):
    """The run of a workflow listing that devops-cli reads: its number."""

    id: int


class _JobTiming(BaseModel):
    """One job of a run: its name, how it ended, and when it started and ended."""

    name: str
    conclusion: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None

    @property
    def ran_seconds(self) -> float | None:
        """The seconds from the start of the job on its runner to its end; None without both."""
        if self.started_at is None or self.completed_at is None:
            return None
        return (self.completed_at - self.started_at).total_seconds()


class _RunJobs(BaseModel):
    """What the jobs endpoint says of a run."""

    jobs: list[_JobTiming]


class _RunArtifact(BaseModel):
    """One artifact of a run: its name, and whether GitHub deleted its files at the end of its
    retention."""

    name: str
    expired: bool = False


class _CreatedIssue(BaseModel):
    """What GitHub says of an issue that it made: its number."""

    number: int


class _CommitRef(BaseModel):
    """The sha of one entry in the list of commits of GitHub."""

    sha: str


class _FileContents(BaseModel):
    """What the contents endpoint says of a path that is not a directory: GitHub gives a file its
    content in base64, and one over 1 MB an empty content with the encoding `none`."""

    type: str
    encoding: str = ""
    content: str = ""


class _CompareFiles(BaseModel):
    """What the compare endpoint says of two commits: the merge base it compares from, and each
    file their diff changes. An answer with no `files` is no answer, and not an empty diff."""

    merge_base: str = Field(validation_alias=AliasPath("merge_base_commit", "sha"))
    files: list[PullRequestFile]


class CompareFiles(NamedTuple):
    """The files a compare answer lists, whether the answer held GitHub's limit of
    `CONST_GITHUB_COMPARE_FILES_LIMIT` files, so the list may be truncated, and the merge base
    commit that GitHub compared from."""

    files: list[PullRequestFile]
    truncated: bool
    merge_base: str


# The GraphQL mutation that turns off an armed auto-merge of the pull request of a node (#8585).
_DISABLE_AUTO_MERGE_MUTATION: Final = (
    "mutation($id: ID!) { disablePullRequestAutoMerge(input: {pullRequestId: $id})"
    " { pullRequest { number } } }"
)


class _TreeEntry(BaseModel):
    path: str
    sha: str
    mode: str = ""


class GitTree(BaseModel):
    """A recursive tree read: the object ID and the git mode of each file, folder, link and
    submodule by its path. An entry with no mode is of no known type.
    GitHub cuts a tree that is too large, so only a path that it names is known."""

    tree: list[_TreeEntry]
    truncated: bool = False


def _read_as[M: BaseModel](model: type[M], answer: Any, *, path: str) -> M:
    """`answer` as a `model`, raising `GitHubUnreadError` naming `path` when it is none."""
    try:
        return model.model_validate(answer)
    except ValidationError as exc:
        bounded = path[:CONST_MAX_ERROR_DETAIL_LENGTH]
        raise GitHubUnreadError(
            f"GitHub's answer to GET {bounded} is no {model.__name__}: "
            f"{exc.error_count()} invalid field(s)",
            details={"path": bounded},
        ) from exc


def _short_search_reason(page: _IssueSearchPage) -> str | None:
    """Why the search's pages cannot hold all of its results, or None when they can: GitHub
    marked the page incomplete, or the search has more results than GitHub returns."""
    if page.incomplete_results:
        return "GitHub marked the search incomplete"
    if page.total_count > CONST_GITHUB_SEARCH_MAX_RESULTS:
        return (
            f"the search has {page.total_count} results, and GitHub returns "
            f"{CONST_GITHUB_SEARCH_MAX_RESULTS} at most"
        )
    return None


class IssueSearchSession(Protocol):
    """Sends one REST request and gives its answer, as `GitHubSession.rest` does. The search of an
    issue phrase reads its pages through it, so a caller with a session of its own uses the same
    walk and the same refusal (#12369)."""

    def rest(self, method: str, path: str, *, accept: str | None = ..., body: Any = ...) -> Any: ...


def _refuse_a_short_search(page: _IssueSearchPage, *, path: str) -> None:
    """Raise `GitHubUnreadError` naming `path` when the search's pages cannot hold all of its
    results."""
    reason = _short_search_reason(page)
    if reason is None:
        return
    bounded = path[:CONST_MAX_ERROR_DETAIL_LENGTH]
    raise GitHubUnreadError(
        f"GitHub's answer to GET {bounded} is not every result: {reason}",
        details={"path": bounded, "total_count": page.total_count},
    )


def search_issue_hits(
    session: IssueSearchSession, repo: str, phrase: str, *, field: str = "body"
) -> list[IssueSearchHit]:
    """Every issue of `repo`, open or closed, whose `field` holds `phrase`, from GitHub's issue
    search: the body by default, or the comments with `field="comments"` (#2419, #12369). Search
    finds text inside an HTML comment too.

    The pages are read by number, 100 issues a page, while the search has more results. A page that
    GitHub marks `incomplete_results`, or a search with more results than search returns
    (`CONST_GITHUB_SEARCH_MAX_RESULTS`), raises `GitHubUnreadError`: a short answer never reads as
    all of them.
    """
    query = f'"{phrase}" in:{field} is:issue repo:{repo}'
    per_page = DEFAULT_GH_REST_PER_PAGE
    hits: list[IssueSearchHit] = []
    for number in range(1, CONST_GITHUB_SEARCH_MAX_RESULTS // per_page + 1):
        path = f"/search/issues?{urlencode({'q': query, 'per_page': per_page, 'page': number})}"
        page = _read_as(_IssueSearchPage, session.rest("GET", path), path=path)
        _refuse_a_short_search(page, path=path)
        hits.extend(page.items)
        if len(hits) >= page.total_count or len(page.items) < per_page:
            break
    return hits


def org_repos_path(org_name: str, *, include_private: bool = True) -> str:
    """The listing of the repositories of an organization, as `get_org_repos` reads it."""
    visibility = "all" if include_private else "public"
    return f"/orgs/{quote(org_name, safe='')}/repos?type={visibility}&per_page={DEFAULT_GH_REST_PER_PAGE}"


def own_repos_path(*, include_private: bool = True) -> str:
    """The listing of the repositories that the session's own account owns, the fallback of
    `get_org_repos` when the organization is the account's login."""
    visibility = "all" if include_private else "public"
    return (
        f"/user/repos?affiliation=owner&visibility={visibility}&per_page={DEFAULT_GH_REST_PER_PAGE}"
    )


def _repo_path(repo: str, tail: str) -> str:
    """The REST path of `tail` under `repo`, with a character that is no part of a path encoded."""
    return f"/repos/{quote(repo, safe='/')}/{tail}"


class GitHubClient:
    """The typed calls devops-cli makes to GitHub, each one a request of the session it holds (#891).

    The session paces, charges and retries every request and names every failure with its error
    class, so a call here returns what GitHub said or raises why it did not.
    """

    def __init__(self, session: GitHubSession) -> None:
        self._session = session
        # The check of the current name of each repository whose issue this client read.
        self._names: dict[str, CurrentName] = {}

    def get_org_repos(
        self,
        org_name: str,
        include_private: bool = True,
        include_forks: bool = False,
        include_archived: bool = True,
    ) -> list[RepoInfo]:
        """The repositories of an organization, or of the session's own account when GitHub says
        `org_name` is no organization and it is the account's login (the ones it owns)."""
        listed_from = org_repos_path(org_name, include_private=include_private)
        try:
            listing = list(self._session.paginate(listed_from))
        except GitHubNotFoundError:
            if org_name != self._session.login:
                raise
            listed_from = own_repos_path(include_private=include_private)
            listing = list(self._session.paginate(listed_from))
        repos = [_read_as(RepoInfo, item, path=listed_from) for item in listing]
        return [
            repo
            for repo in repos
            if (include_private or not repo.private)
            and (include_forks or not repo.fork)
            and (include_archived or not repo.archived)
        ]

    def get_repo_facts(self, repo: str) -> RepositoryFacts:
        """Whether `repo` is private and when GitHub made it (`GET /repos/{owner}/{name}`)."""
        path = f"/repos/{quote(repo, safe='/')}"
        return _read_as(RepositoryFacts, self._session.rest("GET", path), path=path)

    def get_repo_private(self, repo: str) -> bool:
        """Whether GitHub marks `repo` as private (`GET /repos/{owner}/{name}`)."""
        return self.get_repo_facts(repo).private

    # ── Pull requests ─────────────────────────────────────────────────────────

    def get_pull(self, repo: str, number: int) -> PullRequest:
        """The pull request's title, and the commit, branch and repository of its head and base."""
        path = _repo_path(repo, f"pulls/{number}")
        return _read_as(PullRequest, self._session.rest("GET", path), path=path)

    def list_closed_pulls(self, repo: str) -> list[dict[str, Any]]:
        """Return closed pull requests of `repo` (read-only REST pagination)."""
        path = _repo_path(repo, f"pulls?state=closed&per_page={DEFAULT_GH_REST_PER_PAGE}")
        return [dict(item) for item in self._session.paginate(path) if isinstance(item, Mapping)]

    def get_pull_files(self, repo: str, number: int) -> list[PullRequestFilePatch]:
        """The changed files and diff patches of pull request `number` (#6831)."""
        path = _repo_path(repo, f"pulls/{number}/files?per_page={DEFAULT_GH_REST_PER_PAGE}")
        return [
            _read_as(PullRequestFilePatch, item, path=path) for item in self._session.paginate(path)
        ]

    def find_open_pull(
        self, repo: str, *, head: str, base: str | None = None
    ) -> OpenPullRequest | None:
        """Find an open pull request from `head` into `base` in `repo`, or None (#5020)."""
        owner, _, _ = repo.partition("/")
        head_param = head if ":" in head else f"{owner}:{head}"
        endpoint = _repo_path(repo, f"pulls?head={quote(head_param, safe=':/')}&state=open")
        try:
            items = self._session.rest("GET", endpoint)
        except GitHubNotFoundError:
            return None
        if not isinstance(items, list):
            return None
        for item in items:
            if isinstance(item, dict):
                item_base = (
                    item.get("base", {}).get("ref") if isinstance(item.get("base"), dict) else None
                )
                if not base or item_base == base:
                    return _read_as(OpenPullRequest, item, path=endpoint)
        return None

    def create_draft_pull(
        self, repo: str, *, title: str, body: str, head: str, base: str
    ) -> CreatedPull:
        """Open a draft pull request from the branch `head` into `base` (#2654)."""
        path = _repo_path(repo, "pulls")
        payload = {"title": title, "body": body, "head": head, "base": base, "draft": True}
        return _read_as(CreatedPull, self._session.rest("POST", path, body=payload), path=path)

    def request_pull_reviewers(self, repo: str, number: int, reviewers: Sequence[str]) -> None:
        """Request reviews from `reviewers` on pull request `number`."""
        names = missing_pull_reviewers(reviewers)
        if not names:
            return
        path = _repo_path(repo, f"pulls/{number}/requested_reviewers")
        self._session.rest("POST", path, body={"reviewers": list(names)})

    def get_pull_status(self, repo: str, number: int) -> PullStatus:
        """The state, the draft flag, the merge flag and the head commit of the pull request `number`
        (#2665, #2865)."""
        path = _repo_path(repo, f"pulls/{number}")
        return _read_as(PullStatus, self._session.rest("GET", path), path=path)

    def update_pull(
        self, repo: str, number: int, *, title: str | None = None, body: str | None = None
    ) -> None:
        """Set the title and/or the body of the pull request `number` (#2665, #2714, #5020)."""
        payload: dict[str, str] = {}
        if title is not None:
            payload["title"] = title
        if body is not None:
            payload["body"] = body
        if payload:
            path = _repo_path(repo, f"pulls/{number}")
            self._session.rest("PATCH", path, body=payload)

    def comment_on_issue(self, repo: str, number: int, body: str) -> int:
        """Comment `body` on issue `number` and return the id of the new comment, so that a caller
        can change it later (#5025)."""
        path = _repo_path(repo, f"issues/{number}/comments")
        answer = self._session.rest("POST", path, body={"body": body})
        return _read_as(IssueComment, answer, path=path).id

    def comment_on_pull(self, repo: str, number: int, body: str) -> int:
        """Comment `body` on the pull request `number` and return the id of the new comment, so
        that a caller can change it later. GitHub keeps the comments of a pull request on its
        issue (#2665)."""
        return self.comment_on_issue(repo, number, body)

    def review_pull(self, repo: str, number: int, body: str, commit_id: str) -> int:
        """Post `body` as one review of the pull request `number` at the commit `commit_id`, and
        return the id of the review. The event is always `COMMENT`: the method takes no event, so no
        caller approves or asks for changes, and only a person merges (#5521)."""
        path = _repo_path(repo, f"pulls/{number}/reviews")
        answer = self._session.rest(
            "POST", path, body={"body": body, "event": "COMMENT", "commit_id": commit_id}
        )
        return _read_as(PullReview, answer, path=path).id

    def list_pull_reviews(self, repo: str, number: int) -> list[PullReview]:
        """Every review of the pull request `number`, oldest first, all pages read."""
        path = _repo_path(repo, f"pulls/{number}/reviews?per_page={DEFAULT_GH_REST_PER_PAGE}")
        return [_read_as(PullReview, item, path=path) for item in self._session.paginate(path)]

    def close_pull(self, repo: str, number: int) -> None:
        """Close the pull request `number` without a merge."""
        path = _repo_path(repo, f"pulls/{number}")
        self._session.rest("PATCH", path, body={"state": "closed"})

    def disable_auto_merge(self, pull_id: str) -> None:
        """Turn off the auto-merge that an actor armed on the pull request of node `pull_id`
        (#8585). GitHub refuses the mutation when the pull request holds no armed auto-merge,
        which raises `GitHubOperationError`."""
        reply = self.graphql(_DISABLE_AUTO_MERGE_MUTATION, {"id": pull_id})
        errors = reply.get("errors")
        if not errors:
            return
        first = errors[0] if isinstance(errors, list) else errors
        message = first.get("message") if isinstance(first, dict) else first
        raise GitHubOperationError(
            f"GitHub refused to disable the auto-merge of node {pull_id}: "
            f"{message or 'GraphQL error'}"
        )

    def get_file_at(self, repo: str, path: str, ref: str) -> str | None:
        """A file's text at a commit; None when it is absent, binary or too large to fetch.

        Only what GitHub says of the path reads as None: a 404, a directory, a link or submodule,
        a file over 1 MB and bytes that are not UTF-8. A request that fails otherwise, or an
        answer that is no file, raises the session's error.
        """
        endpoint = _repo_path(repo, f"contents/{quote(path, safe='/')}?{urlencode({'ref': ref})}")
        try:
            answer = self._session.rest("GET", endpoint)
        except GitHubNotFoundError:
            return None
        if isinstance(answer, list):
            return None
        contents = _read_as(_FileContents, answer, path=endpoint)
        if contents.type != "file" or contents.encoding != "base64":
            return None
        try:
            return base64.b64decode(contents.content).decode("utf-8")
        except UnicodeDecodeError:
            return None
        except binascii.Error as exc:
            raise GitHubUnreadError(
                f"GitHub's answer to GET {endpoint[:CONST_MAX_ERROR_DETAIL_LENGTH]} is not base64",
                details={"path": endpoint},
            ) from exc

    def tree_at(self, repo: str, commit: str) -> GitTree:
        """Every path that GitHub holds at a commit, in one request.

        GitHub answers 404 for a commit that holds no file, so a 404 names no path and, as a cut
        tree, does not say that a path is absent.
        """
        endpoint = _repo_path(repo, f"git/trees/{quote(commit, safe='')}?recursive=1")
        try:
            answer = self._session.rest("GET", endpoint)
        except GitHubNotFoundError:
            return GitTree(tree=[], truncated=True)
        return _read_as(GitTree, answer, path=endpoint)

    def path_exists_at(self, repo: str, path: str, ref: str) -> bool:
        """Whether GitHub holds something at `path` at a commit: a folder, a link, or a file,
        also one that `get_file_at` reads as None. Only a 404 reads as False."""
        endpoint = _repo_path(repo, f"contents/{quote(path, safe='/')}?{urlencode({'ref': ref})}")
        try:
            self._session.rest("GET", endpoint)
        except GitHubNotFoundError:
            return False
        return True

    def last_commit_of_path(self, repo: str, path: str, ref: str) -> str | None:
        """The sha of the newest commit in the history of `ref` that changes `path`, or None when
        no commit in that history ever held it (#9161). `GET /repos/<repo>/commits?path=` lists
        only the commits that add, change or delete the path, so for a path that `ref` lacks, the
        newest commit is the one that deleted or moved it."""
        query = urlencode({"sha": ref, "path": path, "per_page": 1})
        return self._newest_commit(repo, query, of=path)

    def head_commit(self, repo: str) -> str:
        """The sha of the head commit of the default branch (#11742)."""
        found = self._newest_commit(repo, urlencode({"per_page": 1}), of="the default branch")
        if found is None:
            raise GitHubUnreadError(f"GitHub gives no commit of {repo}", details={"repo": repo})
        return found

    def _newest_commit(self, repo: str, query: str, *, of: str) -> str | None:
        """The sha of the first commit that the listing with `query` gives, or None for none."""
        answer = self._session.rest("GET", _repo_path(repo, f"commits?{query}"))
        if not isinstance(answer, list):
            raise GitHubUnreadError(
                f"GitHub's answer to the history of {of} in {repo} is no list",
                details={"path": of},
            )
        if not answer:
            return None
        return _read_as(_CommitRef, answer[0], path=f"commits of {of}").sha

    def folder_names_at(self, repo: str, path: str, ref: str) -> tuple[str, ...]:
        """The names of the folders in the folder `path` at a commit; none when GitHub has no
        folder there (#6601)."""
        endpoint = _repo_path(repo, f"contents/{quote(path, safe='/')}?{urlencode({'ref': ref})}")
        try:
            answer = self._session.rest("GET", endpoint)
        except GitHubNotFoundError:
            return ()
        if not isinstance(answer, list):
            return ()
        return tuple(
            str(entry["name"])
            for entry in answer
            if isinstance(entry, dict) and entry.get("type") == "dir" and entry.get("name")
        )

    def folder_exists_at(self, repo: str, path: str, ref: str) -> bool:
        """Whether GitHub answers `path` at a commit with the listing of a folder (#3770).

        Git keeps a folder only while it holds a file, so a list answer is the fact that the folder
        exists. `folder_names_at` gives no name for a folder that holds only `.gitkeep`. A 404 and
        the answer of a file read as False.
        """
        endpoint = _repo_path(repo, f"contents/{quote(path, safe='/')}?{urlencode({'ref': ref})}")
        try:
            answer = self._session.rest("GET", endpoint)
        except GitHubNotFoundError:
            return False
        return isinstance(answer, list)

    def get_compare_files(self, repo: str, base: str, head: str) -> CompareFiles:
        """The files that `head` changes since its merge base with `base`, and that merge base,
        from the compare endpoint.

        `base` is a branch or a commit. GitHub compares from the merge base of the two, so with the
        tip of a pull request's base branch this is the diff a squash merge applies (#2530). A pull
        request's `base.sha` is a tip of the base branch that GitHub recorded earlier: GitHub does
        not move it when a merge commit moves the merge base, and the pull request's own file list
        and diff keep that stale base too. GitHub lists at most `CONST_GITHUB_COMPARE_FILES_LIMIT`
        files of one comparison, so a list of that length reads as possibly truncated. A 404, for
        two commits GitHub cannot compare, raises the session's not-found error.
        """
        endpoint = _repo_path(repo, f"compare/{quote(base)}...{quote(head)}?per_page=1")
        compared = _read_as(_CompareFiles, self._session.rest("GET", endpoint), path=endpoint)
        return CompareFiles(
            files=compared.files,
            truncated=len(compared.files) >= CONST_GITHUB_COMPARE_FILES_LIMIT,
            merge_base=compared.merge_base,
        )

    def get_compare_diff(self, repo: str, base: str, head: str) -> str:
        """The unified diff of `head` since its merge base with `base`, from the compare endpoint.

        With the tip of a pull request's base branch as `base`, this is the diff of the files that
        `get_compare_files` lists, and not the diff of the pulls endpoint, which can keep a stale
        `base.sha` after a merge commit moved the merge base (#5346, #5388). GitHub sends a diff as
        text; any other answer raises `GitHubUnreadError`.
        """
        return self._read_diff(_repo_path(repo, f"compare/{quote(base)}...{quote(head)}"))

    def get_pull_comparison(
        self, repo: str, number: int, pull: PullRequest
    ) -> tuple[CompareFiles, bool]:
        """Return changed files and merge base for `pull`, plus whether the merged PR state was used.

        Try `compare/{base.ref}...{head.sha}` first so open and squash-merged pull requests avoid
        stale `pulls/{number}/files` results. When `pull.merged` is true and the compare returns
        zero files (merge-commit or fast-forward merge), read `pulls/{number}/files` with
        `pull.base.sha` as the merge base (#5397).
        """
        base_repo = pull.base.repository or repo
        compared = self.get_compare_files(base_repo, pull.base.ref, pull.head.sha)
        if pull.merged and not compared.files:
            files: list[PullRequestFile] = list(self.get_pull_files(repo, number))
            return CompareFiles(files=files, truncated=False, merge_base=pull.base.sha), True
        return compared, False

    def get_commit_pulls(self, repo: str, sha: str) -> list[CommitPull]:
        """Every pull request that GitHub associates with the commit `sha`, merged or not.

        A squash merge leaves the head of the pull request out of the base branch, and GitHub
        still lists the pull request for that commit. HTTP 422 is GitHub's answer for a commit it
        does not hold, such as one that was never pushed, and reads as no pull request: any other
        failure raises the session's error.
        """
        path = _repo_path(
            repo, f"commits/{quote(sha, safe='')}/pulls?per_page={DEFAULT_GH_REST_PER_PAGE}"
        )
        try:
            listing = list(self._session.paginate(path))
        except GitHubOperationError as exc:
            if exc.details.get("status") == HTTPStatus.UNPROCESSABLE_ENTITY:
                return []
            raise
        return [_read_as(CommitPull, item, path=path) for item in listing]

    def search_issue_bodies(
        self, repo: str, phrase: str, *, field: str = "body"
    ) -> list[IssueSearchHit]:
        """Every issue of `repo`, open or closed, whose `field` holds `phrase`, from GitHub's issue
        search: the body by default, or the comments with `field="comments"` (#2419, #12369).
        Search finds text inside an HTML comment of a body or of a comment too.

        The pages are read by number, 100 issues a page, while the search has more results. A page
        that GitHub marks `incomplete_results`, or a search with more results than search returns
        (`CONST_GITHUB_SEARCH_MAX_RESULTS`), raises `GitHubUnreadError`: a short answer never
        reads as all of them. `GitHubSession.paginate` gives only the items, so it cannot tell.
        """
        return search_issue_hits(self._session, repo, phrase, field=field)

    def get_job_run_times(
        self, repo: str, *, workflow: str, branch: str, job: str, count: int, event: str = "push"
    ) -> list[JobRunTime]:
        """How long `job` ran, and how long it waited in the queue, in each of the last `count`
        completed `event` runs of `workflow` on `branch` where it ran to an end, newest first
        (#2699). It is the read of `get_run_times_of_jobs` for one job."""
        return self.get_run_times_of_jobs(
            repo, workflow=workflow, branch=branch, jobs=(job,), count=count, event=event
        )[job]

    def get_run_times_of_jobs(
        self,
        repo: str,
        *,
        workflow: str,
        branch: str,
        jobs: Sequence[str],
        count: int,
        event: str = "push",
    ) -> dict[str, list[JobRunTime]]:
        """How long each job of `jobs` ran, and how long it waited in the queue, in each of the
        last `count` completed `event` runs of `workflow` on `branch` where it ran to an end, newest
        first (#2699, #6734). An empty `branch` reads the runs of each branch: the listing then
        sends no `branch` parameter, as the pull request runs of a workflow need (#7970).

        The job's own conclusion decides, not the run's. A job that ended `success`, `failure` or
        `timed_out` counts, so a run that failed for another job, such as the guard that reads
        this time, still gives the time of the job. A run that has no job of that name, or whose
        job was skipped or cancelled, is left out for that job. One request for the jobs of a run
        serves every job of `jobs`, so the checks of one workflow cost one request for each run
        (#6734). The listing is read page by page and stops once each job has `count` runs, so
        the jobs of no later run are asked for. It also stops after the jobs of
        `DEFAULT_CI_JOB_TIME_MAX_RUNS` runs, so a job that runs only in some runs, or a name
        that no run holds, costs a bounded number of requests (#6734). Fewer than `count` runs
        come back for a job when the runs read hold fewer.
        """
        query = urlencode(
            {
                **({"branch": branch} if branch else {}),
                "event": event,
                "status": "completed",
                "per_page": DEFAULT_GH_REST_PER_PAGE,
            }
        )
        listing = _repo_path(repo, f"actions/workflows/{quote(workflow, safe='')}/runs?{query}")
        times: dict[str, list[JobRunTime]] = {job: [] for job in jobs}
        runs = self._session.paginate(listing, iterable_key="workflow_runs")
        read = 0
        try:
            for read, item in enumerate(runs, start=1):
                run = _read_as(_WorkflowRunRef, item, path=listing)
                run_jobs = self._run_jobs(repo, run.id)
                for job, held in times.items():
                    took = self._job_run_time(run_jobs, run.id, job) if len(held) < count else None
                    if took is not None:
                        held.append(took)
                if read >= DEFAULT_CI_JOB_TIME_MAX_RUNS or all(
                    len(held) >= count for held in times.values()
                ):
                    break
        except GitHubNotFoundError as exc:
            # A 404 before the first run is the listing itself: there is no such workflow.
            if read:
                raise
            raise GitHubWorkflowNotFoundError(repo, workflow) from exc
        return times

    def _run_jobs(self, repo: str, run_id: int) -> list[_JobTiming]:
        """The jobs of the run `run_id`, as one page of the jobs endpoint gives them."""
        path = _repo_path(repo, f"actions/runs/{run_id}/jobs?per_page={DEFAULT_GH_REST_PER_PAGE}")
        return _read_as(_RunJobs, self._session.rest("GET", path), path=path).jobs

    @staticmethod
    def _job_run_time(jobs: Sequence[_JobTiming], run_id: int, job: str) -> JobRunTime | None:
        """How long the check `job` ran among the `jobs` of the run `run_id`, and how long it
        waited in the queue; None if it did not run to an end.

        A check that runs in shards (#3050) is the job `job`, which joins them, and the shard jobs
        named `<job> (…)`. The shards run side by side and the join starts after the last of them,
        so the check ran for its slowest shard plus the join. The rest of the span, from the first
        start of any of them to the end of `job`, is time in the queue: the account runs a fixed
        number of jobs at one time, so a shard or the join can wait long for a runner (#4634). A
        run with no shard job ran for the time of `job` alone.
        """
        last = next(
            (j for j in jobs if j.name == job and j.conclusion in _JOB_ENDED_CONCLUSIONS), None
        )
        if last is None or last.started_at is None or last.completed_at is None:
            return None
        shards = [
            j
            for j in jobs
            if j.name.startswith(f"{job} (") and j.conclusion != "skipped" and j.started_at
        ]
        slowest = max((s for j in shards if (s := j.ran_seconds) is not None), default=0.0)
        seconds = slowest + (last.completed_at - last.started_at).total_seconds()
        first = min([last.started_at, *(j.started_at for j in shards if j.started_at)])
        span = (last.completed_at - first).total_seconds()
        return JobRunTime(run_id=run_id, seconds=seconds, queue_seconds=span - seconds)

    def get_run_artifact_names(self, repo: str, run_id: int) -> list[str]:
        """The names of the artifacts of the workflow run `run_id` that GitHub still holds: an
        artifact past its retention is left out (#5247)."""
        path = _repo_path(
            repo, f"actions/runs/{run_id}/artifacts?per_page={DEFAULT_GH_REST_PER_PAGE}"
        )
        artifacts = (
            _read_as(_RunArtifact, item, path=path)
            for item in self._session.paginate(path, iterable_key="artifacts")
        )
        return [artifact.name for artifact in artifacts if not artifact.expired]

    # ── Issue reads of the stage planner (#3238) ──────────────────────────────

    def get_issue(self, repo: str, number: int) -> IssueView:
        """The issue or pull request `number`, raising `GitHubNotFoundError` when `repo` has none.
        The session follows the redirect of a transferred issue, so an answer can name the issue
        at its new place: that answer raises `GitHubNotAnIssueError`, a `GitHubNotFoundError`.
        So do the status 410 of a deleted issue and a 301 that the session does not follow. An
        answer under the old name of a renamed repository is taken (`CurrentName`)."""
        path = _repo_path(repo, f"issues/{number}")
        try:
            answer = self._session.rest("GET", path)
        except GitHubNotFoundError:
            raise
        except GitHubOperationError as failed:
            if says_no_issue(failed):
                raise GitHubNotAnIssueError(repo, number, operation=_ISSUE_READ) from failed
            raise
        found = _read_as(IssueView, answer, path=path)
        if not found.answers(number, self._current_name(repo)):
            raise GitHubNotAnIssueError(repo, number, operation=_ISSUE_READ)
        return found

    def is_repository(self, repo: str, *named: RepoRef) -> bool:
        """Whether a name of `named` is the repository `repo`: its name, or the name that GitHub
        gives it now, after a rename or an owner move (`CurrentName`). The present name is read
        only when no name is `repo` itself."""
        if RepoRef(repo) in named:
            return True
        current = self._current_name(repo)
        return any(current.names(name) for name in named)

    def _current_name(self, repo: str) -> CurrentName:
        """The check of the name that GitHub gives `repo` now, one for each repository in the
        life of the client, so the name is read at most one time."""
        if repo not in self._names:
            self._names[repo] = CurrentName(repo, partial(self._full_name, repo))
        return self._names[repo]

    def _full_name(self, repo: str) -> str | None:
        """The `full_name` of `repos/<repo>` now, or None when GitHub has no such repository."""
        path = _repo_path(repo, "").rstrip("/")
        try:
            answer = self._session.rest("GET", path)
        except GitHubNotFoundError:
            return None
        return _read_as(_RepositoryName, answer, path=path).full_name

    def list_open_issues(self, repo: str, *, limit: int) -> list[IssueView]:
        """At most `limit` open issues of `repo` from the issues listing, skipping pull requests."""
        if limit <= 0:
            return []
        path = _repo_path(repo, f"issues?state=open&per_page={DEFAULT_GH_REST_PER_PAGE}")
        issues: list[IssueView] = []
        for raw in self._session.paginate(path):
            entry = _read_as(IssueView, raw, path=path)
            if entry.is_pull_request:
                continue
            issues.append(entry)
            if len(issues) >= limit:
                break
        return issues

    def get_last_comments(
        self, repo: str, number: int, *, total: int, count: int
    ) -> list[CommentView]:
        """The last comments of the issue, oldest first, each with its author. `total` is the
        number of comments the issue holds. The last page is read, and the page before it when
        the last one holds fewer than `count`. The answer holds each comment of the pages read,
        so it holds the last `count` comments and a caller can filter the comments by author
        before it cuts them."""
        if total <= 0 or count <= 0:
            return []
        per_page = DEFAULT_GH_REST_PER_PAGE
        last_page = -(-total // per_page)
        comments: list[CommentView] = []
        for page in range(last_page, max(0, last_page - 2), -1):
            path = _repo_path(repo, f"issues/{number}/comments?per_page={per_page}&page={page}")
            listing = self._session.rest("GET", path)
            comments = [_read_as(CommentView, item, path=path) for item in listing] + comments
            if len(comments) >= count:
                break
        return comments

    def get_issue_comments(
        self, repo: str, number: int, *, total: int | None = None
    ) -> list[CommentView]:
        """Every comment of the issue, oldest first, each with its author."""
        if total == 0:
            return []
        per_page = DEFAULT_GH_REST_PER_PAGE
        comments: list[CommentView] = []
        page = 1
        while True:
            path = _repo_path(repo, f"issues/{number}/comments?per_page={per_page}&page={page}")
            listing = self._session.rest("GET", path)
            batch = [_read_as(CommentView, item, path=path) for item in listing]
            comments.extend(batch)
            if len(batch) < per_page or (total is not None and len(comments) >= total):
                break
            page += 1
        return comments

    def get_closing_pull(self, repo: str, number: int) -> int | None:
        """The number of the merged pull request that closed the issue, or None when the issue was
        closed by hand, is open, or the pull request of the closing commit did not merge. The
        closing commit is the one of the issue's last `closed` event."""
        path = _repo_path(repo, f"issues/{number}/events?per_page={DEFAULT_GH_REST_PER_PAGE}")
        events = [_read_as(_IssueEvent, item, path=path) for item in self._session.paginate(path)]
        closing = [event.commit_id for event in events if event.event == "closed"]
        if not closing or closing[-1] is None:
            return None
        merged = [pull for pull in self.get_commit_pulls(repo, closing[-1]) if pull.merged_at]
        return merged[0].number if merged else None

    def last_reopened_at(self, repo: str, number: int) -> datetime | None:
        """When a person last reopened the issue, or None when its events hold no `reopened`
        event (#10577)."""
        path = _repo_path(repo, f"issues/{number}/events?per_page={DEFAULT_GH_REST_PER_PAGE}")
        events = [_read_as(_IssueEvent, item, path=path) for item in self._session.paginate(path)]
        times = [
            event.created_at for event in events if event.event == "reopened" and event.created_at
        ]
        return max(times) if times else None

    def search_open_items(self, repo: str, terms: str, *, limit: int) -> list[OpenItem]:
        """At most `limit` open issues and pull requests of `repo` whose text holds `terms`."""
        return self.search_items(repo, terms, limit=limit)

    def search_items(
        self,
        repo: str,
        terms: str,
        *,
        limit: int,
        state: ItemState = "open",
        since: date | None = None,
        until: date | None = None,
        label: str = "",
    ) -> list[OpenItem]:
        """At most `limit` issues and pull requests of `repo` in `state` whose text holds `terms`,
        from GitHub's issue search. `since` and `until` are the first and the last day of the close or of the merge, and
        `label` is one label of the items (#12130). A colon and a quote leave the terms first, and
        a quote leaves the label, so they name no search qualifier such as `repo:` of another
        repository."""
        words = " ".join(terms.replace(":", " ").replace('"', " ").split())
        parts = [words, f"repo:{repo}", f"is:{state}"]
        if since is not None or until is not None:
            parts.append(f"{state}:{since or '*'}..{until or '*'}")
        if name := " ".join(label.replace('"', " ").split()):
            parts.append(f'label:"{name}"')
        query = " ".join(part for part in parts if part)
        path = f"/search/issues?{urlencode({'q': query, 'per_page': limit})}"
        return _read_as(_OpenItemPage, self._session.rest("GET", path), path=path).items

    def can_be_assigned(self, repo: str, login: str) -> bool:
        """Whether GitHub can assign `login` to an issue in `repo` ("Check if a user can be
        assigned"): a 204 reads as True, and only a 404 reads as False."""
        path = _repo_path(repo, f"assignees/{quote(login, safe='')}")
        try:
            self._session.rest("GET", path)
        except GitHubNotFoundError:
            return False
        return True

    def create_issue(
        self,
        repo: str,
        *,
        title: str,
        body: str,
        labels: Sequence[str],
        assignees: Sequence[str] = (),
    ) -> int:
        """File an issue with `title`, `body`, `labels` and `assignees` in `repo`; return its
        number. An issue with no assignee sends no `assignees` key. GitHub refuses the request
        with HTTP 422 (`Validation Failed`, field `assignees`) when it cannot assign a login in
        `repo`, so a caller that must open the issue checks each login with `can_be_assigned`
        first. GitHub drops the assignees with no error only when the caller has no push access
        ("Create an issue")."""
        path = _repo_path(repo, "issues")
        payload: dict[str, Any] = {"title": title, "body": body, "labels": list(labels)}
        if assignees:
            payload["assignees"] = list(assignees)
        return _read_as(
            _CreatedIssue, self._session.rest("POST", path, body=payload), path=path
        ).number

    def add_assignees(self, repo: str, number: int, logins: Sequence[str]) -> None:
        """Add `logins` to the assignees of the issue `number` in `repo` in one `POST` ("Add
        assignees to an issue"). GitHub keeps the assignees that the issue has. A caller checks
        each login with `can_be_assigned` first (#9613)."""
        path = _repo_path(repo, f"issues/{number}/assignees")
        self._session.rest("POST", path, body={"assignees": list(logins)})

    def update_issue_body(self, repo: str, number: int, body: str) -> None:
        """Replace the body of the issue `number` with `body` in one `PATCH` of the issue. The
        title, the labels and the state stay as they are (#6199)."""
        path = _repo_path(repo, f"issues/{number}")
        self._session.rest("PATCH", path, body={"body": body})

    def close_issue(self, repo: str, number: int, *, reason: str = "completed") -> None:
        """Close the issue `number` in `repo` with state_reason `reason`."""
        path = _repo_path(repo, f"issues/{number}")
        self._session.rest("PATCH", path, body={"state": "closed", "state_reason": reason})

    def create_issue_comment(self, repo: str, number: int, body: str) -> None:
        """Post `body` as a comment on the issue or pull request `number`."""
        path = _repo_path(repo, f"issues/{number}/comments")
        self._session.rest("POST", path, body={"body": body})

    def list_issue_comments(self, repo: str, number: int) -> list[IssueComment]:
        """Every comment on the issue or pull request `number`, oldest first, all pages read."""
        path = _repo_path(repo, f"issues/{number}/comments?per_page={DEFAULT_GH_REST_PER_PAGE}")
        return [_read_as(IssueComment, item, path=path) for item in self._session.paginate(path)]

    def update_issue_comment(self, repo: str, comment_id: int, body: str) -> None:
        """Replace the text of the comment `comment_id` with `body`."""
        path = _repo_path(repo, f"issues/comments/{comment_id}")
        self._session.rest("PATCH", path, body={"body": body})

    def get_pr_diff(self, repo: str, number: int) -> str:
        """The pull request's unified diff, read through the GitHub session.

        GitHub sends a diff as text; any other answer, JSON or a body without a content type,
        raises `GitHubUnreadError`. A pull request with no changes returns an empty string.
        """
        return self._read_diff(_repo_path(repo, f"pulls/{number}"))

    def _read_diff(self, path: str) -> str:
        """The diff GitHub serves at `path` in the diff media type, raising `GitHubUnreadError`
        for an answer that is not text."""
        diff = self._session.rest("GET", path, accept=CONST_GITHUB_DIFF_MEDIA_TYPE)
        if not isinstance(diff, str):
            raise GitHubUnreadError(
                f"GitHub's answer to GET {path} is no diff: {type(diff).__name__}",
                details={"path": path},
            )
        return diff

    def graphql(self, query: str, variables: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Send one GraphQL request through the session and return its answer, with its `data`.

        The session paces and charges the request as a `graphql` request, so the read counts once
        in `devops_cli_github_requests_total`. An answer that is no GraphQL object raises
        `GitHubUnreadError`.
        """
        payload: dict[str, Any] = {"query": query}
        if variables:
            payload["variables"] = dict(variables)
        path = f"/{CONST_GH_API_GRAPHQL_ENDPOINT}"
        answer = self._session.rest("POST", path, body=payload)
        if not isinstance(answer, dict):
            raise GitHubUnreadError(
                f"GitHub's answer to POST {path} is no GraphQL object: {type(answer).__name__}",
                details={"path": path},
            )
        _extract_graphql_ratelimit_json(answer, identity_rate_limiter(self._session.identity.key))
        return answer


def parse_paginated_json(text: str) -> list[dict[str, Any]]:
    """Parse one or multiple concatenated JSON documents or arrays from gh api --paginate."""
    cleaned = text.strip()
    if not cleaned:
        return []
    decoder = json.JSONDecoder()
    items: list[dict[str, Any]] = []
    idx = 0
    length = len(cleaned)
    while idx < length:
        while idx < length and cleaned[idx].isspace():
            idx += 1
        if idx >= length:
            break
        try:
            obj, end_idx = decoder.raw_decode(cleaned, idx)
            idx = end_idx
            if isinstance(obj, list):
                items.extend(item for item in obj if isinstance(item, dict))
            elif isinstance(obj, dict):
                items.append(obj)
        except json.JSONDecodeError:
            break
    return items


class GhCliClient:
    """GitHub client backed by the gh CLI tool for local operations without raw PATs."""

    def __init__(self, default_repo: str | None = None) -> None:
        self.default_repo = default_repo

    def _run_label_command(self, cmd: list[str], *, quiet: bool = False) -> str:
        """Run a `gh label` subcommand and return its output, raising when gh fails."""
        res = run_gh(cmd, check=False, quiet=quiet)
        if res.returncode != 0:
            stderr = res.stderr.strip()[:CONST_MAX_ERROR_DETAIL_LENGTH]
            raise GitHubOperationError(
                f"gh label {cmd[2]} failed with exit code {res.returncode}: {stderr}",
                operation=f"gh_label_{cmd[2]}",
                details={"stderr": stderr},
            )
        return res.stdout

    def get_labels(self, repo: str) -> list[dict[str, Any]]:
        target_repo = repo or self.default_repo or ""
        cmd = [
            CONST_GH_CLI,
            "label",
            "list",
            "--json",
            "name,color,description",
            "--limit",
            str(DEFAULT_GH_LABEL_LIST_LIMIT),
        ]
        if target_repo:
            cmd.extend(["--repo", target_repo])
        stdout = self._run_label_command(cmd, quiet=True)
        if not stdout.strip():
            return []
        try:
            return json.loads(stdout)  # type: ignore[no-any-return]
        except json.JSONDecodeError as exc:
            raise GitHubOperationError(
                f"gh label list returned output that is not JSON: {exc}",
                operation="gh_label_list",
            ) from exc

    def create_label(self, repo: str, name: str, color: str, description: str = "") -> None:
        target_repo = repo or self.default_repo or ""
        cmd = [
            CONST_GH_CLI,
            "label",
            "create",
            name,
            "--color",
            color.lstrip("#"),
            "--description",
            description,
        ]
        if target_repo:
            cmd.extend(["--repo", target_repo])
        self._run_label_command(cmd)

    def edit_label(self, repo: str, name: str, color: str, description: str = "") -> None:
        target_repo = repo or self.default_repo or ""
        cmd = [
            CONST_GH_CLI,
            "label",
            "edit",
            name,
            "--color",
            color.lstrip("#"),
            "--description",
            description,
        ]
        if target_repo:
            cmd.extend(["--repo", target_repo])
        self._run_label_command(cmd)

    def delete_label(self, repo: str, name: str) -> None:
        target_repo = repo or self.default_repo or ""
        cmd = [
            CONST_GH_CLI,
            "label",
            "delete",
            name,
            "--yes",
        ]
        if target_repo:
            cmd.extend(["--repo", target_repo])
        self._run_label_command(cmd)

    def api(self, endpoint: str, paginate: bool = False, include: bool = False) -> str:
        """Execute a GitHub API request via rate-managed run_gh. With `include`, gh prints the
        status line and the headers of the answer before its body, such as its `Link`."""
        cmd = [CONST_GH_CLI, "api"]
        if paginate:
            cmd.append("--paginate")
        if include:
            cmd.append("--include")
        cmd.append(endpoint)
        timeout = (
            DEFAULT_GH_API_PAGINATE_TIMEOUT_SECONDS
            if paginate
            else DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS
        )
        res = run_gh(cmd, check=False, quiet=True, timeout=timeout)
        if res.returncode != 0:
            classified = classify_gh_failure(
                res.stderr, exit_code=res.returncode, operation="gh_api"
            )
            if classified is not None:
                classified.details.setdefault("stderr", res.stderr)
                classified.details.setdefault("endpoint", endpoint)
                raise classified
            raise GitHubOperationError(
                f"gh api call failed with exit code {res.returncode}: {res.stderr.strip()}",
                operation="gh_api",
                details={"endpoint": endpoint, "stderr": res.stderr},
            )
        return res.stdout
