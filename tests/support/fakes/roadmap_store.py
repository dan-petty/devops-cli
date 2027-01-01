"""The roadmap store faked for tests: the roadmap held in process, with no I/O (#3744).

It keeps the promises the GitHub adapter keeps, so the contract suite runs against it. A test
seeds milestones with `seed_milestone`, issues with `seed_issue`, pull requests with `seed_pull`
and labels with `seed_label`, and acts as a person with
`as_actor`: a person's writes change labels and record changes under their name, but never
touch the job record. Each issue keeps its body as GitHub does, the record block included, and
every read takes the block out with the same rules as the GitHub adapter.

A person also labels, unlabels, closes and reopens issues through the helpers below; each
records the change a poll would find. Every write to an issue, a comment included, moves its
`updated_at`, as on GitHub. `seed_evidence` makes a piece of evidence one GitHub confirms, and
`seed_commit` a commit on the default branch that changed a path. Every write the store makes
as a job, not as a person, is kept in `job_writes`, so a test can check what a job wrote and
that a preview wrote nothing.

A job's write of a field compares the issue's value with the value the store last wrote to
that field, else with the value of the Item the caller passes, as the GitHub adapter does: a
person's change since raises before anything changes.

`tests/roadmap/stores/test_roadmap_store_contract.py` holds the fake to `GitHubRoadmapStore`, so a test
can rely on it for the promises the GitHub adapter keeps.

A test makes a job's write fail as a `gh` call fails part-way through a run with `fail_write`: a
502, a timeout or a secondary rate limit, before GitHub applies the write or after it. `writes`
names every write the job made or tried, in order. `fail_listing` makes the next listing of a
repository directory fail, and `listed` names every directory that was listed. `fail_read`
makes a read of the repository, such as its visibility or its changes, fail, and `reads` names every read of an Item and
of the last change of a path, in order.
"""

from __future__ import annotations

import functools
import logging
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Concatenate, Final, cast

from devops_cli.config.constants import (
    CONST_GH_ISSUE_STATE_REASON_REOPENED,
    CONST_ROADMAP_JOB_COMMENT_MARKERS,
)
from devops_cli.exceptions import git as git_errors
from devops_cli.exceptions.git import GitHubFileNotFoundError, GitHubOperationError
from devops_cli.roadmap.stores import store as record_store
from devops_cli.roadmap.stores.store import (
    Candidate,
    Change,
    ChangeKind,
    CloseReason,
    Closure,
    CommentTarget,
    Evidence,
    GitHubState,
    IssueComment,
    IssueRecord,
    Item,
    ItemField,
    JobComment,
    Milestone,
    OpenPull,
    RepositoryFacts,
    RepositoryLabel,
    RoadmapStore,
    TitleRename,
    already_closed,
    as_utc,
    decode_job_record,
    encode_job_record,
    field_label,
    find_milestone,
    is_fixed_since,
    item_of,
    milestone_edits,
    milestone_order,
    relabeled,
    require_milestone,
    require_same_body,
    require_unchanged,
    require_value,
    select_candidates,
    select_items,
    split_record,
    with_record,
)

# The reads that `fail_read` can fail.
READS = frozenset(
    {
        "changes_since",
        "comments_on",
        "issues_with_comment_phrase",
        "newest_issue_number",
        "reference_facts",
        "repository_file",
        "repository_is_private",
        "search_code",
        "search_repositories",
    }
)

DEFAULT_ROADMAP_MEMORY_REPO = "example/roadmap"
DEFAULT_ROADMAP_MEMORY_ACTOR = "devops-cli"
# The author of an issue the fake opens: GitHub gives every issue an association.
DEFAULT_ROADMAP_MEMORY_AUTHOR_ASSOCIATION = "OWNER"

# The store's writes, any of which a gh call can fail part-way through a run. `label_issue` is
# intake's first write (#1360).
WRITES = frozenset(
    {
        "add_sub_issue",
        "comment",
        "create_issue",
        "edit_comment",
        "label_issue",
        "set_field",
        "set_fields",
        "set_marks",
        "unlabel_issue",
        "write_issue_body",
    }
)

REGISTRY_COUNTS: Final[tuple[tuple[str, str, str], ...]] = (
    ("table", "WRITES", "tests/support/fakes/roadmap_store.py"),
)


@dataclass(frozen=True)
class Fault:
    """The write that fails: the `at`-th, counted from 1, of the writes named `write` on issue
    `item` (any write, on any item, when None); none when `at` is 0. With `applied`, it applies
    and then reports the failure."""

    at: int = 0
    applied: bool = False
    write: str | None = None
    item: int | None = None
    error: Exception | None = None


def _changed_at(comment: IssueComment) -> datetime:
    """When `comment` last changed: its last edit, else its creation. Read by name, so that the
    fail-to-pass replay loads this module against a base tree whose comment has no edit time."""
    return getattr(comment, "updated_at", None) or comment.created_at


def _own_record(held: Mapping[str, Any], number: int) -> Mapping[str, Any]:
    """The record `held` of issue `number` as a read takes it (`own_record`, #7347): empty when
    it was written for another issue. Read by name, so that the fail-to-pass replay runs this
    module against a base tree whose store reads each block as the record of its issue."""
    own = getattr(record_store, "own_record", None)
    return held if own is None else own(held, number=number)


def _number(args: tuple[object, ...]) -> int | None:
    """The issue a write touches: its Item's number, or the number it is given."""
    first = args[0] if args else None
    if isinstance(first, Item):
        return first.number
    return first if isinstance(first, int) else None


def _write[**P, R](
    method: Callable[Concatenate[InMemoryRoadmapStore, P], R],
) -> Callable[Concatenate[InMemoryRoadmapStore, P], R]:
    """Mark a method as a write a gh call can fail: the view counts it, and the fault it holds
    may fail it."""

    @functools.wraps(method)
    def attempt(self: InMemoryRoadmapStore, *args: P.args, **kwargs: P.kwargs) -> R:
        return self._attempt(method.__name__, _number(args), lambda: method(self, *args, **kwargs))

    return cast("Callable[Concatenate[InMemoryRoadmapStore, P], R]", attempt)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class JobWrite:
    """One write the store made as a job: the operation, the issue or milestone it touched, and
    the field or mark it set with its value."""

    operation: str
    number: int | None = None
    key: str | None = None
    value: str | None = None


@dataclass(frozen=True)
class _Posted:
    """What the store says of a comment that it was asked to post (`PostedComment`). The fake
    keeps its own value, so it imports no name that the base tree of a fail-to-pass replay
    lacks."""

    url: str | None
    posted: bool

    def __bool__(self) -> bool:
        return self.posted


@dataclass(frozen=True)
class _ClosedPull:
    """In-memory closed pull request value matching `ClosedPull` without importing new names."""

    number: int
    head_ref: str
    head_sha: str = ""
    closed_at: datetime | None = None
    merged_at: datetime | None = None


@dataclass(frozen=True)
class _BranchHead:
    """In-memory branch head value matching `BranchHead` without importing new names."""

    name: str
    head_sha: str = ""


@dataclass
class _Roadmap:
    """The state every view of one in-memory roadmap shares. Each issue's body is held as
    GitHub holds it, its record block included."""

    repo: str
    clock: Callable[[], datetime]
    milestones: dict[int, Milestone] = field(default_factory=dict)
    issues: dict[int, IssueRecord] = field(default_factory=dict)
    # The numbers of the issues that block each issue, by number (#1127).
    blockers: dict[int, list[int]] = field(default_factory=dict)
    changes: list[Change] = field(default_factory=list)
    comments: dict[int, list[IssueComment]] = field(default_factory=dict)
    files: dict[tuple[str, str | None], str] = field(default_factory=dict)
    # When each commit on the default branch that changed a path was made, by path.
    commits: dict[str, list[datetime]] = field(default_factory=dict)
    closures: dict[int, list[Closure]] = field(default_factory=dict)
    # When the title of each issue changed, by number (#3486).
    renames: dict[int, list[TitleRename]] = field(default_factory=dict)
    evidence: set[Evidence] = field(default_factory=set)
    job_writes: list[JobWrite] = field(default_factory=list)
    is_private: bool = False
    # The repositories `seed_repository` made, by full name.
    repositories: dict[str, RepositoryFacts] = field(default_factory=dict)
    # The head branch and draft state of each pull request `seed_pull` made, by number.
    pulls: dict[int, tuple[str, bool]] = field(default_factory=dict)
    branches: set[str] = field(default_factory=set)
    branch_heads: dict[str, str] = field(default_factory=dict)
    commit_times: dict[str, datetime] = field(default_factory=dict)
    heads: dict[int, str] = field(default_factory=dict)
    pull_paths: dict[int, tuple[str, ...]] = field(default_factory=dict)
    failing: set[str] = field(default_factory=set)
    labels: list[RepositoryLabel] = field(default_factory=list)
    # The package URLs of the SBOM that `seed_dependencies` made.
    purls: list[str] = field(default_factory=list)
    # Issues that left the repository whose stale listing record drops on first read/write (#7363).
    left_on_read: set[int] = field(default_factory=set)
    logged_left: set[int] = field(default_factory=set)
    # The files of other repositories, by repository, path and ref (#4672).
    other_files: dict[tuple[str, str, str | None], str] = field(default_factory=dict)
    # What GitHub's code search and repository search answer for each query, and the reference
    # facts of each repository, by full name (#4672).
    code_hits: dict[str, list[Any]] = field(default_factory=dict)
    found_repositories: dict[str, list[Any]] = field(default_factory=dict)
    reference_facts: dict[str, Any] = field(default_factory=dict)


logger = logging.getLogger(__name__)


def _not_an_issue(repo: str, number: int, operation: str) -> GitHubOperationError:
    """The error of a number that is no issue of `repo`, as the GitHub store raises it:
    `GitHubNotAnIssueError` (#7337). A replay of the tests on a source tree from before that
    class gets the `GitHubOperationError` that the store of that tree raises, so the module reads
    the class from the module of the errors and imports no name that such a tree lacks."""
    typed = getattr(git_errors, "GitHubNotAnIssueError", None)
    if typed is not None:
        return cast("GitHubOperationError", typed(repo, number, operation=operation))
    return GitHubOperationError(
        f"#{number} is not an issue of {repo}.", operation=operation, details={"number": number}
    )


class InMemoryRoadmapStore(RoadmapStore):
    """The roadmap in memory: milestones, issues and pull requests, and their labels."""

    def __init__(
        self,
        *,
        is_private: bool = False,
        repo: str = DEFAULT_ROADMAP_MEMORY_REPO,
        actor: str = DEFAULT_ROADMAP_MEMORY_ACTOR,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._roadmap = _Roadmap(repo=repo, clock=clock, is_private=is_private)
        self._actor = actor
        self._writes_job_record = True
        # The value this view last wrote to each field of each issue.
        self._written: dict[tuple[int, ItemField], str | None] = {}
        self._fault = Fault()
        self._counted_writes = 0
        self._listing_error: Exception | None = None
        self._read_errors: dict[str, Exception] = {}
        # Every write this view made or tried, and every directory it listed, in order.
        self.writes: list[str] = []
        self.listed: list[str] = []
        # Every read of an Item (`item`), of an issue (`issue`) and of a path's last change
        # (`path_changed_at`).
        self.reads: list[str] = []
        # How many times this view read the SBOM.
        self.sbom_reads = 0
        # Each code search, each repository search, each read of the reference facts of a
        # repository and each read of a file of another repository, in order (#4672).
        self.code_searches: list[str] = []
        self.repository_searches: list[str] = []
        self.reference_reads: list[str] = []
        self.other_file_reads: list[tuple[str, str, str | None]] = []

    def as_actor(self, actor: str) -> InMemoryRoadmapStore:
        """The same roadmap, written by a person: changes carry their name, and no job record."""
        person = InMemoryRoadmapStore(actor=actor)
        person._roadmap, person._writes_job_record = self._roadmap, False
        return person

    def fail_write(
        self,
        *,
        at: int = 1,
        applied: bool = False,
        write: str | None = None,
        item: int | None = None,
        error: Exception | None = None,
    ) -> None:
        """Fail one write of this view as a gh call fails: the `at`-th, counted from 1, of the
        writes named `write` on issue `item` (any write, on any item, when None) raises `error`,
        else `GitHubOperationError`, once. With `applied`, GitHub applied the write and the call
        still reports a failure, so the change stays in place; else nothing changes."""
        if write is not None and write not in WRITES:
            raise ValueError(f"{write} is no write of the store.")
        self._fault = Fault(at=at, applied=applied, write=write, item=item, error=error)
        self._counted_writes = 0

    def fail_listing(self, error: Exception) -> None:
        """Make the next listing of a repository directory raise `error`."""
        self._listing_error = error

    def fail_read(self, read: str, error: Exception | None) -> None:
        """Make every call of the store method `read` raise `error`, until `error` is None. The
        reads that can fail are `repository_is_private`, `repository_file`, `changes_since`,
        `newest_issue_number`, `comments_on`, `issues_with_comment_phrase`, `search_code`,
        `search_repositories` and `reference_facts`."""
        if read not in READS:
            raise ValueError(f"{read} is no read that the fake can fail.")
        if error is None:
            self._read_errors.pop(read, None)
        else:
            self._read_errors[read] = error

    def _readable(self, read: str) -> None:
        """Raise the error `fail_read` set for `read`, if any."""
        if read in self._read_errors:
            raise self._read_errors[read]

    def _attempt[R](self, name: str, number: int | None, apply: Callable[[], R]) -> R:
        """Make a write, or fail it as the fault says."""
        self.writes.append(name)
        fault = self._fault
        counted = fault.write in (None, name) and fault.item in (None, number)
        self._counted_writes += counted
        failing = counted and self._counted_writes == fault.at
        if failing and not fault.applied:
            raise fault.error or GitHubOperationError("HTTP 502", operation="roadmap.write")
        done = apply()
        if failing:
            raise fault.error or GitHubOperationError(
                "HTTP 502 after the write applied", operation="roadmap.write"
            )
        return done

    # ── Seeding ──

    def seed_milestone(
        self,
        title: str,
        *,
        description: str = "",
        due_on: date | None = None,
        state: GitHubState = GitHubState.OPEN,
    ) -> Milestone:
        """Create a milestone as a person does on GitHub, returning it; the next number names it."""
        number = max(self._roadmap.milestones, default=0) + 1
        closed_at = self._roadmap.clock() if state is GitHubState.CLOSED else None
        self._roadmap.milestones[number] = Milestone(
            number=number,
            title=title,
            description=description,
            state=state,
            due_on=due_on,
            closed_at=closed_at,
        )
        return self._counted(self._roadmap.milestones[number])

    def seed_issue(
        self,
        title: str,
        *,
        body: str = "",
        state: GitHubState = GitHubState.OPEN,
        state_reason: str | None = None,
        labels: Iterable[str] = (),
        fields: Mapping[ItemField, str] | None = None,
        milestone: str | None = None,
        pull_request: bool = False,
        author_association: str | None = DEFAULT_ROADMAP_MEMORY_AUTHOR_ASSOCIATION,
        author_login: str | None = None,
        sub_issues: int = 0,
        sub_issues_closed: int = 0,
        parent: int | None = None,
        updated_at: datetime | None = None,
        closed_at: datetime | None = None,
        merged_at: datetime | None = None,
    ) -> int:
        """Open an issue (or a pull request) as GitHub would, returning its number.

        `fields` adds the label of each field's value to `labels`, as a person sets them, with
        no job record; a Priority makes the issue an Item. `milestone` is the title of a seeded
        milestone. Seeding records no change. `author_association` is the author's relation to
        the repository, the owner's unless given, since GitHub gives one for every issue, and
        `author_login` is the author's login.
        `sub_issues` is how many sub-issues GitHub records for it, `sub_issues_closed` how many of
        them are closed, and `parent` is the issue
        that has it as a sub-issue. The issue is created now by the store's clock, and closed
        now when seeded closed, and last changed at `updated_at` when that is given. `body` is
        kept as given, so a test can seed a record block. A closed issue closed at `closed_at`
        when that is given, and a pull request merged at `merged_at` when that is given.
        """
        if milestone is not None:
            require_milestone(self._roadmap.milestones.values(), milestone, "roadmap.issue.seed")
        number = len(self._roadmap.issues) + 1
        kind = "pull" if pull_request else "issues"
        now = self._roadmap.clock()
        given = (*labels, *(field_label(f, value) for f, value in (fields or {}).items()))
        self._roadmap.issues[number] = IssueRecord(
            id=number,
            number=number,
            title=title,
            url=f"https://github.com/{self._roadmap.repo}/{kind}/{number}",
            body=body,
            state=state,
            state_reason=state_reason,
            labels=given,
            milestone=milestone,
            pull_request=pull_request,
            author_association=author_association,
            author_login=author_login,
            created_at=now,
            updated_at=as_utc(updated_at) if updated_at is not None else now,
            closed_at=(
                (as_utc(closed_at) if closed_at is not None else now)
                if state is GitHubState.CLOSED
                else None
            ),
            merged_at=as_utc(merged_at) if merged_at is not None else None,
            sub_issues=sub_issues,
            sub_issues_completed=sub_issues_closed,
            parent=parent,
        )
        return number

    def seed_blocked_by(self, blocked: int, blocker: int) -> None:
        """Record that issue `blocker` blocks issue `blocked`, as a person links them on GitHub:
        the issue listing then counts the blocker. Seeding records no change (#1127)."""
        issue = self._require_issue(blocked, "roadmap.issue.seed_blocked_by")
        self._require_issue(blocker, "roadmap.issue.seed_blocked_by")
        held = self._roadmap.blockers.setdefault(blocked, [])
        if blocker not in held:
            held.append(blocker)
        self._roadmap.issues[blocked] = issue.model_copy(update={"blocked_by": len(held)})

    def seed_pull(
        self,
        title: str,
        *,
        head_ref: str,
        draft: bool = False,
        state: GitHubState = GitHubState.OPEN,
        updated_at: datetime | None = None,
        closed_at: datetime | None = None,
        merged_at: datetime | None = None,
        head_sha: str = "",
        checks_failed: bool = False,
        labels: Iterable[str] = (),
    ) -> int:
        """Open a pull request on the branch `head_ref`, a draft when `draft`, returning its
        number. It is an issue that is a pull request, so it shares the numbers of the issues.
        Its head commit is `head_sha`, and `checks_failed` makes a check run of that commit fail."""
        number = self.seed_issue(
            title,
            state=state,
            pull_request=True,
            updated_at=updated_at,
            closed_at=closed_at,
            merged_at=merged_at,
            labels=labels,
        )
        self._roadmap.pulls[number] = (head_ref, draft)
        self._roadmap.heads[number] = head_sha
        if checks_failed:
            self._roadmap.failing.add(head_sha)
        return number

    def seed_pull_files(self, number: int, *paths: str) -> None:
        """Record the paths that pull request `number` changed, as GitHub lists them."""
        self._roadmap.pull_paths[number] = paths

    def seed_branch(
        self,
        name: str,
        *,
        head_sha: str = "",
        committed_at: datetime | None = None,
    ) -> None:
        """Record a repository branch named `name` (#8345)."""
        self._roadmap.branches.add(name)
        if head_sha:
            self._roadmap.branch_heads[name] = head_sha
            if committed_at is not None:
                self._roadmap.commit_times[head_sha] = as_utc(committed_at)

    def seed_label(self, name: str, color: str, description: str = "") -> None:
        """Add a label to the repository, as a person does on GitHub."""
        self._roadmap.labels.append(
            RepositoryLabel(name=name, color=color, description=description)
        )

    def seed_label_change(
        self, number: int, label: str, at: datetime, *, actor: str | None = "person"
    ) -> None:
        """Record that `actor` set `label` on issue `number` at `at`, as the events of the issue
        report it (#9817)."""
        self._roadmap.changes.append(
            Change(kind=ChangeKind.LABELED, number=number, actor=actor, at=at, label=label)
        )

    def seed_file(self, path: str, text: str, *, ref: str | None = None) -> None:
        """Commit `text` at `path` on `ref`, or on the default branch when `ref` is None."""
        self._roadmap.files[(path, ref)] = text

    def seed_visibility(self, *, is_private: bool) -> None:
        """Set whether the repository is private."""
        self._roadmap.is_private = is_private

    def seed_commit(self, path: str, *, at: datetime) -> None:
        """Record a commit on the default branch, made at `at`, that changed `path`."""
        self._roadmap.commits.setdefault(path, []).append(as_utc(at))

    def seed_repository(self, facts: RepositoryFacts) -> None:
        """Make the repository `facts` describe, which GitHub knows."""
        self._roadmap.repositories[facts.full_name] = facts

    def seed_dependencies(self, *purls: str) -> None:
        """Add `purls` to the SBOM that the dependency graph of the repository exports."""
        self._roadmap.purls.extend(purls)

    def seed_code_search(self, query: str, *hits: Any) -> None:
        """Make GitHub's code search answer `query` with `hits`; any other query finds nothing."""
        self._roadmap.code_hits[query] = list(hits)

    def seed_repository_search(self, query: str, *repositories: Any) -> None:
        """Make GitHub's repository search answer `query` with `repositories`; any other query
        finds nothing."""
        self._roadmap.found_repositories[query] = list(repositories)

    def seed_reference_facts(self, facts: Any) -> None:
        """Make the repository whose reference facts are `facts`, which GitHub knows."""
        self._roadmap.reference_facts[facts.full_name] = facts

    def seed_other_file(
        self, repository: str, path: str, text: str, *, ref: str | None = None
    ) -> None:
        """Commit `text` at `path` on `ref` of the repository `repository`, which is not this
        one."""
        self._roadmap.other_files[(repository, path, ref)] = text

    def raw_body(self, number: int) -> str:
        """Issue `number`'s body as GitHub holds it, its record block included."""
        return self._require_issue(number, "roadmap.issue.read_body").body

    def job_writes(self) -> list[JobWrite]:
        """Every write the store made as a job, oldest first; a person's writes are not kept."""
        return list(self._roadmap.job_writes)

    # ── What a person does on GitHub ──

    def add_label(self, number: int, label: str) -> None:
        """Label issue `number`, as a person does on GitHub; a label it holds stays one."""
        issue = self._require_issue(number, "roadmap.issue.label")
        if label not in issue.labels:
            self._relabel(issue, (*issue.labels, label))

    def remove_label(self, number: int, label: str) -> None:
        """Take `label` off issue `number`, as a person does on GitHub."""
        issue = self._require_issue(number, "roadmap.issue.unlabel")
        self._relabel(issue, tuple(held for held in issue.labels if held != label))

    def reopen_issue(self, number: int) -> None:
        """Reopen a closed issue, as a person does on GitHub."""
        issue = self._require_issue(number, "roadmap.issue.reopen")
        if issue.state is GitHubState.CLOSED:
            self._update_issue(
                issue,
                state=GitHubState.OPEN,
                state_reason=CONST_GH_ISSUE_STATE_REASON_REOPENED,
                closed_at=None,
            )
            self._count_completed(issue, -1)
            self._closure(number, ChangeKind.REOPENED)
            self._record(ChangeKind.REOPENED, number)

    def close_by_hand(self, number: int, reason: CloseReason) -> None:
        """Close an issue without a comment, as a person's bulk close does on GitHub."""
        self._close(self._require_issue(number, "roadmap.issue.close"), reason)

    def move_by_hand(self, number: int, milestone: str | None) -> None:
        """Put issue `number` in the milestone `milestone` names, or in none, as a person does."""
        issue = self._require_issue(number, "roadmap.issue.milestone")
        target = (
            None
            if milestone is None
            else require_milestone(self.milestones(), milestone, "roadmap.issue.milestone").title
        )
        self._update_issue(issue, milestone=target)

    def edit_body_by_hand(self, number: int, body: str) -> None:
        """Write `body` as the whole body of issue `number`, as a person does in GitHub's editor,
        which shows the record block as text."""
        self._update_issue(self._require_issue(number, "roadmap.issue.edit"), body=body)

    def rename_by_hand(self, number: int, title: str) -> None:
        """Write `title` as the title of issue `number`, as a person does, which the timeline
        records as a rename."""
        self._rename(self._require_issue(number, "roadmap.issue.rename"), title, by_person=True)

    def seed_evidence(self, evidence: Evidence) -> None:
        """Make `evidence` one GitHub confirms: the advisory, failed run or commit exists."""
        self._roadmap.evidence.add(evidence)

    # ── Milestones ──

    def milestones(self) -> list[Milestone]:
        """Every milestone, open and closed, by due date and then by number."""
        counted = (self._counted(milestone) for milestone in self._roadmap.milestones.values())
        return sorted(counted, key=milestone_order)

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
        """Change only the given fields of the milestone `name` names, raising if there is none.

        A new title is the one its issues show from then on: GitHub keeps a milestone by its
        number, so a rename moves nothing.
        """
        milestones = self.milestones()
        current = require_milestone(milestones, name, "roadmap.milestone.edit")
        edits = milestone_edits(
            milestones, current, title=title, description=description, due_on=due_on, state=state
        )
        edited = current.model_copy(update=edits | self._closed_at(current, edits.get("state")))
        self._roadmap.milestones[current.number] = edited
        if edited.title != current.title:
            self._retitle(current.title, edited.title)
        self._log("edit_milestone", current.number, value=str(edits.get("state") or "") or None)
        return self._counted(edited)

    def close_milestone(self, name: str) -> Milestone:
        """Close the milestone `name` names, raising if there is none."""
        return self.edit_milestone(name, state=GitHubState.CLOSED)

    # ── Issues ──

    def issues(self) -> list[IssueRecord]:
        """Every issue, open and closed, Item or not; never pull requests."""
        return [
            self._read(issue) for issue in self._roadmap.issues.values() if not issue.pull_request
        ]

    def fixed_before(self, since: datetime) -> list[IssueRecord]:
        """The issues closed as completed and the pull requests merged at or after `since`."""
        return [
            self._read(issue)
            for issue in self._roadmap.issues.values()
            if is_fixed_since(issue, since)
        ]

    def pull_paths(self, number: int) -> tuple[str, ...]:
        """The paths that pull request `number` changed."""
        return self._roadmap.pull_paths.get(number, ())

    @_write
    def create_issue(self, title: str, body: str, *, labels: Sequence[str] = ()) -> IssueRecord:
        """Open an issue with `title`, `body` and `labels`, returning it."""
        number = self.seed_issue(title, body=body, labels=labels)
        self._log("create_issue", number, value=title)
        return self._read(self._roadmap.issues[number])

    def blocked_by(
        self, number: int, *, service_repos: Collection[str] | None = None
    ) -> list[int | str]:
        """The numbers of the issues that block issue `number`, in the order they were linked. The
        fake holds the blockers of this repository only, so `service_repos` changes nothing."""
        self._require_issue(number, "roadmap.blocked_by")
        return list(self._roadmap.blockers.get(number, ()))

    @_write
    def add_sub_issue(self, parent: int, child: int) -> None:
        """Add issue `child` as a sub-issue of issue `parent`."""
        parent_issue = self._require_issue(parent, "roadmap.add_sub_issue")
        child_issue = self._require_issue(child, "roadmap.add_sub_issue")
        closed = int(child_issue.state is GitHubState.CLOSED)
        self._update_issue(
            parent_issue,
            sub_issues=parent_issue.sub_issues + 1,
            sub_issues_completed=parent_issue.sub_issues_completed + closed,
        )
        self._update_issue(child_issue, parent=parent)
        self._log("add_sub_issue", parent, value=str(child))

    @_write
    def add_blocked_by(self, blocked: int, blocker: int) -> None:
        """Mark issue `blocked` as blocked by issue `blocker`."""
        blocked_issue = self._require_issue(blocked, "roadmap.add_blocked_by")
        self._require_issue(blocker, "roadmap.add_blocked_by")
        held = self._roadmap.blockers.setdefault(blocked, [])
        if blocker not in held:
            held.append(blocker)
        self._roadmap.issues[blocked] = blocked_issue.model_copy(update={"blocked_by": len(held)})
        self._log("add_blocked_by", blocked, value=str(blocker))

    def set_title(self, number: int, title: str) -> None:
        """Write `title` as the title of issue `number`, raising if it is not an issue."""
        self._rename(self._require_issue(number, "roadmap.issue.set_title"), title, by_person=False)
        self._log("set_title", number, value=title)

    def pull_title(self, number: int) -> str | None:
        """The title of pull request `number`, or None when `number` is no pull request."""
        issue = self._roadmap.issues.get(number)
        return issue.title if issue is not None and issue.pull_request else None

    def leave(self, number: int) -> None:
        """Mark seeded `number` as having left the repository while still in cached listings (#7363)."""
        self._roadmap.left_on_read.add(number)

    def _drop_left(self, number: int, *, log: bool = True) -> bool:
        """Drop `number` if it left the repository and log one warning line."""
        if number not in self._roadmap.left_on_read and number in self._roadmap.issues:
            return False
        was_left = number in self._roadmap.left_on_read
        if was_left:
            self._roadmap.left_on_read.discard(number)
            self._roadmap.issues.pop(number, None)
        if log and was_left and number not in self._roadmap.logged_left:
            self._roadmap.logged_left.add(number)
            logger.warning(
                "#%d is no issue of %s now. The store leaves it out.",
                number,
                self._roadmap.repo,
            )
        return was_left

    def last_title_rename(self, number: int) -> TitleRename | None:
        """The newest change of the title of issue `number`, with whether a person made it, or
        None."""
        if self._drop_left(number):
            raise _not_an_issue(self._roadmap.repo, number, "roadmap.read")
        return max(self._roadmap.renames.get(number, []), key=lambda r: r.at, default=None)

    def closures(self, number: int) -> list[Closure]:
        """Every close and reopen of issue `number`, oldest first."""
        if self._drop_left(number):
            raise _not_an_issue(self._roadmap.repo, number, "roadmap.read")
        return list(self._roadmap.closures.get(number, []))

    @_write
    def label_issue(self, number: int, label: str) -> None:
        """Add `label` to issue or pull request `number`, keeping its other labels; a label it
        holds stays one. GitHub labels a pull request through the issues endpoint (#2748)."""
        issue = self._require_issue(number, "roadmap.issue.label", pull_request=True)
        if label not in issue.labels:
            self._relabel(issue, (*issue.labels, label))
        self._log("label_issue", number, value=label)

    @_write
    def unlabel_issue(self, number: int, label: str) -> None:
        """Remove `label` from issue or pull request `number`, keeping its other labels."""
        issue = self._require_issue(number, "roadmap.issue.unlabel", pull_request=True)
        if label not in issue.labels:
            raise GitHubOperationError(
                f"#{number} does not hold the label '{label}'.",
                operation="roadmap.issue.unlabel",
                details={"number": number, "label": label},
            )
        self._relabel(issue, tuple(held for held in issue.labels if held != label))
        self._log("unlabel_issue", number, value=label)

    def evidence_holds(self, evidence: Evidence) -> bool:
        """Whether the evidence was seeded as one GitHub confirms."""
        return evidence in self._roadmap.evidence

    def job_comment(self, target: CommentTarget, comment: JobComment) -> _Posted:
        """Write one job comment (`STATE` or `EVENT`) on issue or pull request `target` (#6200)."""
        from devops_cli.roadmap.stores.job_comments import write_job_comment

        def create_fn(rendered: str) -> str | None:
            self._refuse_a_body_repeat(target.number, rendered)
            self._attempt(
                "comment",
                target.number,
                lambda: self._comment(target.number, rendered, pull_request=target.is_pull_request),
            )
            return self._roadmap.comments[target.number][-1].url

        result = write_job_comment(
            target.number,
            comment,
            list_comments=lambda: self.comments_on(target.number),
            create_comment=create_fn,
            edit_comment=lambda cid, rendered: self.edit_comment(target.number, cid, rendered),
            actor=self._actor,
            now=self._roadmap.clock(),
            make_result=lambda url, posted: _Posted(url, posted=posted),
        )
        return result  # type: ignore[no-any-return]

    def _refuse_a_body_repeat(self, number: int, rendered: str) -> None:
        """Fail a test whose job comment holds a content line of the body of its issue (#6193).
        The owner rule of 2026-11-17: a job posts nothing to a comment that the body holds. A
        content line is a line of text that is no blank, no hidden marker, no heading and no table
        rule. A person comment and an old comment are not looked at."""
        issue = self._roadmap.issues.get(number)
        if issue is None:
            return
        body_lines = {line.strip() for line in _content_lines(issue.body or "")}
        repeated = [line for line in _content_lines(rendered) if line.strip() in body_lines]
        assert not repeated, f"The job comment on #{number} repeats the body: {repeated[0]!r}"

    def person_comment(self, number: int, body: str) -> _Posted:
        """Post an unmarked person-authored comment (#6200)."""
        self._attempt("comment", number, lambda: self._comment(number, body))
        return _Posted(self._roadmap.comments[number][-1].url, posted=True)

    def comment(self, number: int, body: str, *, allow_repeat: bool = False) -> _Posted:
        """Comment `body` on issue `number`, and give the page of the comment, as the GitHub
        adapter does (#6194). Unless `allow_repeat` is true (#6378), a repeat of a recent
        comment of the same roadmap job there is no write, and gives the page of that comment
        (#4793)."""
        if not allow_repeat and self._refused_repeat(number, body):
            return _Posted(self._repeated_page(number, body), posted=False)
        self._attempt("comment", number, lambda: self._comment(number, body))
        return _Posted(self._roadmap.comments[number][-1].url, posted=True)

    def _refused_repeat(self, number: int, body: str) -> bool:
        if not any(marker in body for marker in CONST_ROADMAP_JOB_COMMENT_MARKERS):
            return False
        # Imported here, and only for a comment of a job, so that the fail-to-pass replay loads
        # this module, and posts a person's comment, against a base tree that has no guard yet.
        from devops_cli.roadmap.stores.comment_repeat import refused_repeat

        return bool(
            refused_repeat(
                number, body, lambda: self.comments_on(number), now=self._roadmap.clock()
            )
        )

    def _repeated_page(self, number: int, body: str) -> str | None:
        """The page of the newest comment on issue `number` whose text is the text of `body`, as
        the guard compares texts: the comment that a refused repeat repeats (#6194). The fake
        finds it in its own comments, so it reads no name that the base tree of a fail-to-pass
        replay lacks."""
        from devops_cli.roadmap.stores.comment_repeat import fingerprint

        wanted = fingerprint(body)
        held = reversed(self.comments_on(number))
        return next((c.url for c in held if fingerprint(c.body) == wanted), None)

    def _comment(self, number: int, body: str, *, pull_request: bool = False) -> None:
        issue = self._require_issue(number, "roadmap.issue.comment", pull_request=pull_request)
        self._update_issue(issue)
        made_id = self._next_comment_id()
        made = IssueComment(
            body=body,
            created_at=as_utc(self._roadmap.clock()),
            id=made_id,
            author_association=DEFAULT_ROADMAP_MEMORY_AUTHOR_ASSOCIATION,
            author_login=self._actor,
            url=f"{issue.url}#issuecomment-{made_id}",
        )
        self._roadmap.comments.setdefault(number, []).append(made)
        self._log("comment", number, value=body)

    def _next_comment_id(self) -> int:
        """The id of the next comment, as GitHub gives each comment of the repository one."""
        return 1 + sum(len(comments) for comments in self._roadmap.comments.values())

    def edit_comment(self, number: int, comment_id: int, body: str) -> None:
        """Write `body` as the text of the comment `comment_id` on issue `number`, which moves the
        time of its last edit, as the GitHub adapter does (#6197). A comment that the issue does
        not hold raises, as GitHub answers 404."""
        self._attempt("edit_comment", number, lambda: self._edit_comment(number, comment_id, body))

    def _edit_comment(self, number: int, comment_id: int, body: str) -> None:
        comments = self._roadmap.comments.get(number, [])
        index = next((i for i, c in enumerate(comments) if c.id == comment_id), None)
        if index is None:
            raise GitHubOperationError(
                f"Issue #{number} holds no comment {comment_id}.",
                operation="roadmap.issue.edit_comment",
            )
        comments[index] = comments[index].model_copy(
            update={"body": body, "updated_at": as_utc(self._roadmap.clock())}
        )
        self._log("edit_comment", number, value=body)

    def seed_comment(
        self,
        number: int,
        body: str,
        *,
        author_association: str | None = DEFAULT_ROADMAP_MEMORY_AUTHOR_ASSOCIATION,
        author_login: str | None = None,
        url: str | None = None,
    ) -> None:
        """Add a comment as another commenter made it, with their relation to the repository and
        their login, as GitHub gives them: the owner's relation unless given, since GitHub gives
        one for every comment. Seeding records no change and no write. A pull request takes a
        comment as it does on GitHub, and the comment says so (#2754). `url` is the page of the
        comment, which a job names (#6167)."""
        issue = self._require_issue(number, "roadmap.issue.seed_comment", pull_request=True)
        made = IssueComment(
            body=body,
            created_at=as_utc(self._roadmap.clock()),
            id=self._next_comment_id(),
            author_association=author_association,
            author_login=author_login,
            on_pull_request=issue.pull_request,
            url=url,
        )
        self._roadmap.comments.setdefault(number, []).append(made)

    def comments_on(self, number: int) -> list[IssueComment]:
        """Every comment on issue `number`, oldest first, or the error `fail_read` set."""
        self._readable("comments_on")
        if self._drop_left(number):
            raise _not_an_issue(self._roadmap.repo, number, "roadmap.read")
        return list(self._roadmap.comments.get(number, []))

    def issues_with_comment_phrase(self, phrase: str) -> frozenset[int]:
        """The numbers of the issues whose seeded comment holds `phrase` as a substring, as the
        text match of GitHub's issue search of the comments does, or the error `fail_read` set
        (#12369)."""
        self._readable("issues_with_comment_phrase")
        return frozenset(
            number
            for number, comments in self._roadmap.comments.items()
            if any(phrase in comment.body for comment in comments)
        )

    def comments_since(self, since: datetime | None) -> Iterator[IssueComment]:
        """The comments of every issue, newest first by creation, changed at or after `since` (all
        of them when None), as GitHub lists them: an edited comment changed at its last edit, so
        it can come with an older creation time."""
        cutoff = None if since is None else as_utc(since)
        made = (comment for comments in self._roadmap.comments.values() for comment in comments)
        wanted = (c for c in made if cutoff is None or _changed_at(c) >= cutoff)
        return reversed(sorted(wanted, key=lambda comment: comment.created_at))

    def close(self, number: int, reason: CloseReason, *, comment: str | None = None) -> None:
        """Post `comment` on issue `number` when given, then close it for `reason`. A pull
        request, a missing issue and a closed issue are refused before any write."""
        issue = self._require_issue(number, "roadmap.issue.close")
        if issue.state is GitHubState.CLOSED:
            raise already_closed(number, {"number": number})
        if comment is not None and not self._refused_repeat(number, comment):
            self._comment(number, comment)
        self._close(self._roadmap.issues[number], reason)
        self._log("close", number, value=reason.value)

    def path_changed_at(self, path: str) -> datetime | None:
        """When the newest commit `seed_commit` recorded for `path` was made, or None."""
        self.reads.append("path_changed_at")
        return max(self._roadmap.commits.get(path, []), default=None)

    def repository_file(
        self, path: str, *, ref: str | None = None, repository: str | None = None
    ) -> str:
        """The text committed at `path` on `ref`, raising when there is none, or the error
        `fail_read` set: of this repository, or of `repository` when it is given."""
        self._readable("repository_file")
        if repository is None:
            text = self._roadmap.files.get((path, ref))
        else:
            self.other_file_reads.append((repository, path, ref))
            text = self._roadmap.other_files.get((repository, path, ref))
        if text is None:
            raise GitHubFileNotFoundError(
                f"{repository or self._roadmap.repo} has no {path} on "
                f"{ref or 'its default branch'}.",
                operation="roadmap.read",
                details={"path": path[:256], "ref": (ref or "")[:256]},
            )
        return text

    def repository_files(self, directory: str, *, ref: str | None = None) -> list[str]:
        """The sorted paths of the files committed directly in `directory` on `ref`, raising when
        none is."""
        self.listed.append(directory)
        if self._listing_error is not None:
            error, self._listing_error = self._listing_error, None
            raise error
        found = sorted(
            path
            for path, at in self._roadmap.files
            if at == ref and path.rpartition("/")[0] == directory
        )
        if not found:
            raise GitHubFileNotFoundError(
                f"{self._roadmap.repo} has no {directory} on {ref or 'its default branch'}.",
                operation="roadmap.read",
                details={"path": directory[:256], "ref": (ref or "")[:256]},
            )
        return found

    def repository_file_texts(
        self, directory: str, *, wanted: Callable[[str], bool]
    ) -> dict[str, str]:
        """The texts of the `wanted` files committed directly in `directory` on the default branch,
        in the order of their paths, raising when the directory holds no file."""
        return {
            path: self._roadmap.files[path, None]
            for path in self.repository_files(directory)
            if wanted(path)
        }

    def repository_directories(self, directory: str, *, ref: str | None = None) -> list[str]:
        """The sorted paths of the folders committed directly in `directory` on `ref`, raising when
        none is."""
        self.listed.append(directory)
        if self._listing_error is not None:
            error, self._listing_error = self._listing_error, None
            raise error
        prefix = f"{directory}/"
        found = sorted(
            {
                f"{prefix}{path.removeprefix(prefix).partition('/')[0]}"
                for path, at in self._roadmap.files
                if at == ref and path.startswith(prefix) and "/" in path.removeprefix(prefix)
            }
        )
        if not found:
            raise GitHubFileNotFoundError(
                f"{self._roadmap.repo} has no {directory} on {ref or 'its default branch'}.",
                operation="roadmap.read",
                details={"path": directory[:256], "ref": (ref or "")[:256]},
            )
        return found

    def repository_is_private(self) -> bool:
        """Whether the repository is private, or the error `fail_read` set."""
        self._readable("repository_is_private")
        return self._roadmap.is_private

    def repository_facts(self, full_name: str) -> RepositoryFacts | None:
        """The facts `seed_repository` gave for `full_name`, or None."""
        return self._roadmap.repositories.get(full_name)

    def dependency_purls(self) -> list[str]:
        """The package URLs that `seed_dependencies` gave, or the error `fail_read` set."""
        self._readable("dependency_purls")
        self.sbom_reads += 1
        return list(self._roadmap.purls)

    def search_code(self, query: str, *, limit: int) -> list[Any]:
        """The first `limit` hits that `seed_code_search` gave for `query`, or the error
        `fail_read` set."""
        self.code_searches.append(query)
        self._readable("search_code")
        return list(self._roadmap.code_hits.get(query, []))[:limit]

    def search_repositories(self, query: str, *, limit: int) -> list[Any]:
        """The first `limit` repositories that `seed_repository_search` gave for `query`, or the
        error `fail_read` set."""
        self.repository_searches.append(query)
        self._readable("search_repositories")
        return list(self._roadmap.found_repositories.get(query, []))[:limit]

    def reference_facts(self, full_name: str) -> Any:
        """The facts `seed_reference_facts` gave for `full_name`, or None, or the error
        `fail_read` set."""
        self.reference_reads.append(full_name)
        self._readable("reference_facts")
        return self._roadmap.reference_facts.get(full_name)

    def read_issue_body(self, number: int) -> str:
        """The body of issue `number`, with no record block, raising if it is not an issue of
        this repository."""
        return self._read(self._require_issue(number, "roadmap.issue.read_body")).body

    @_write
    def write_issue_body(self, number: int, body: str) -> None:
        """Write `body` as the body of issue `number`, keeping its record block, raising if it
        is not an issue of this repository."""
        issue = self._require_issue(number, "roadmap.issue.write_body")
        self._update_issue(issue, body=with_record(body, self._block(issue)))
        self._log("write_issue_body", number, value=body)

    # ── Items ──

    def item(self, number: int, *, fresh: bool = False) -> Item | None:
        """The Item numbered `number`, or None when that issue is no Item."""
        del fresh
        self.reads.append("item")
        self._drop_left(number)
        issue = self._roadmap.issues.get(number)
        return next(iter(select_items([self._read(issue)])), None) if issue else None

    def issue(self, number: int, *, fresh: bool = False) -> IssueRecord | None:
        """The issue numbered `number`, Item or not, or None when it is a pull request or there is
        none."""
        del fresh
        self.reads.append("issue")
        self._drop_left(number)
        issue = self._roadmap.issues.get(number)
        return self._read(issue) if issue and not issue.pull_request else None

    def items(self, *, milestone: int | None = None) -> list[Item]:
        """Every Item, open and closed, or only those in the milestone numbered `milestone`."""
        issues = list(self._roadmap.issues.values())
        if milestone is not None:
            held = self._roadmap.milestones.get(milestone)
            title = held.title if held is not None else None
            issues = [issue for issue in issues if title is not None and issue.milestone == title]
        return select_items(self._read(issue) for issue in issues)

    def backlog(self) -> list[Item]:
        """The open Items in no milestone."""
        return [
            item
            for item in self.items()
            if item.state is GitHubState.OPEN and item.milestone is None
        ]

    def open_issues(self) -> list[IssueRecord]:
        """The open issues, Item or not."""
        issues = (self._read(issue) for issue in self._roadmap.issues.values())
        return [
            issue for issue in issues if issue.state is GitHubState.OPEN and not issue.pull_request
        ]

    def open_items(self) -> list[Item]:
        """The open Items."""
        return select_items(self.open_issues())

    def open_pulls(self) -> list[OpenPull]:
        """The open pull requests that `seed_pull` made."""
        pulls = (
            (self._roadmap.issues[number], head_ref, draft)
            for number, (head_ref, draft) in self._roadmap.pulls.items()
        )
        return [
            OpenPull(
                number=issue.number,
                title=issue.title,
                url=issue.url,
                head_ref=head_ref,
                head_sha=self._roadmap.heads.get(issue.number, ""),
                draft=draft,
                updated_at=issue.updated_at or self._roadmap.clock(),
            )
            for issue, head_ref, draft in pulls
            if issue.state is GitHubState.OPEN
        ]

    def branch_names(self) -> set[str]:
        """The branch names that `seed_branch` recorded (#8345)."""
        return set(self._roadmap.branches)

    def closed_pulls(self) -> list[Any]:
        """The closed pull requests that `seed_pull` made (#8937)."""
        return [
            _ClosedPull(
                number=issue.number,
                head_ref=head_ref,
                head_sha=self._roadmap.heads.get(issue.number, ""),
                closed_at=issue.closed_at,
                merged_at=issue.merged_at,
            )
            for number, (head_ref, _draft) in self._roadmap.pulls.items()
            if (issue := self._roadmap.issues.get(number)) is not None
            and issue.state is GitHubState.CLOSED
        ]

    def branch_heads(self) -> list[Any]:
        """The branch names and head commit SHAs recorded by `seed_branch` (#8937)."""
        return [
            _BranchHead(name=name, head_sha=self._roadmap.branch_heads.get(name, ""))
            for name in sorted(self._roadmap.branches)
        ]

    def commit_at(self, sha: str) -> datetime | None:
        """When commit `sha` was committed, or None when unknown (#8937)."""
        return self._roadmap.commit_times.get(sha)

    @_write
    def delete_branch(self, name: str) -> None:
        """Delete a seeded branch by name (#8937)."""
        self._roadmap.branches.discard(name)
        self._roadmap.branch_heads.pop(name, None)
        self._log("delete_branch", value=name)

    def labelled_pulls(self, label: str) -> list[int]:
        """The open pull requests that `seed_issue` made with `label`, lowest number first."""
        issues = (self._read(issue) for issue in self._roadmap.issues.values())
        return sorted(
            issue.number
            for issue in issues
            if issue.pull_request and issue.state is GitHubState.OPEN and label in issue.labels
        )

    def failed_checks(self, head_sha: str) -> bool:
        """Whether a check run of the commit `head_sha` failed, as the seeded pulls say."""
        return head_sha in self._roadmap.failing

    def repository_labels(self) -> list[RepositoryLabel]:
        """The labels that `seed_label` made."""
        return list(self._roadmap.labels)

    def candidates(self) -> list[Candidate]:
        """The open issues of the repository that hold no Priority."""
        return select_candidates(self._read(issue) for issue in self._roadmap.issues.values())

    def changes_since(self, since: datetime, *, except_actor: str | None = None) -> list[Change]:
        """The changes made at or after `since`, oldest first, without those `except_actor`
        made; an empty actor leaves out nothing."""
        self._readable("changes_since")
        cutoff = as_utc(since)
        skipped = except_actor or None
        return [
            change
            for change in self._roadmap.changes
            if change.at >= cutoff and (skipped is None or change.actor != skipped)
        ]

    def newest_issue_number(self) -> int | None:
        """The highest number of an issue that is no pull request, or None when none is seeded
        (#4540)."""
        self._readable("newest_issue_number")
        issues = self._roadmap.issues.values()
        return max((issue.number for issue in issues if not issue.pull_request), default=None)

    def label_changes(self, number: int) -> list[Change]:
        """The labeled and unlabeled changes of issue `number` that its writes recorded, oldest
        first (#2919)."""
        if self._drop_left(number):
            raise _not_an_issue(self._roadmap.repo, number, "roadmap.read")
        return [
            change
            for change in self._roadmap.changes
            if change.number == number and change.kind in (ChangeKind.LABELED, ChangeKind.UNLABELED)
        ]

    # ── Item writes ──

    @_write
    def set_field(
        self,
        item: Item,
        field: ItemField,
        value: str | None,
        *,
        marks: Mapping[Any, str | int | None] | None = None,
        body: str | None = None,
    ) -> None:
        """Replace the field's label family on the Item's issue and, as a job, record the value
        and `marks` in its record block, in one step; with `body`, the same step writes the body
        too. `job_writes` keeps the body's entry, the field's entry, then one entry for each mark.
        A job's write of a field a person changed since raises."""
        operation = "roadmap.item.set_field"
        require_value(field, value, operation)
        issue = self._require_issue(item.number, operation)
        if self._writes_job_record:
            now = item_of(self._read(issue)).field_value(field)
            read = self._written.get((item.number, field), item.field_value(field))
            require_unchanged(f"#{item.number}", field, read, now, value, operation)
        self._require_same_body(issue, item, body, operation)
        changes = {field: value, **(marks or {})}
        self._relabel(issue, relabeled(issue.labels, field, value), changes, body)
        self._written[(item.number, field)] = value
        self._log_body(item.number, body)
        self._log("set_field", item.number, field.value, value)
        for mark, marked in (marks or {}).items():
            self._log("set_mark", item.number, mark.value, marked)

    @_write
    def set_fields(
        self,
        item: Item,
        fields: Mapping[ItemField, str | None],
        *,
        body: str | None = None,
    ) -> None:
        """Replace the label family of each field and record each value in one step; with `body`,
        the same step writes the body too. `job_writes` keeps the body's entry, then one entry for
        each field, in the order of `fields`. A job's write of a field a person changed since
        raises."""
        operation = "roadmap.item.set_fields"
        if not fields:
            return
        for item_field, value in fields.items():
            require_value(item_field, value, operation)
        issue = self._require_issue(item.number, operation)
        if self._writes_job_record:
            held = item_of(self._read(issue))
            for item_field, value in fields.items():
                read = self._written.get((item.number, item_field), item.field_value(item_field))
                require_unchanged(
                    f"#{item.number}",
                    item_field,
                    read,
                    held.field_value(item_field),
                    value,
                    operation,
                )
        self._require_same_body(issue, item, body, operation)
        labels = issue.labels
        for item_field, value in fields.items():
            labels = relabeled(labels, item_field, value)
        self._relabel(issue, labels, dict(fields), body)
        for item_field, value in fields.items():
            self._written[(item.number, item_field)] = value
        self._log_body(item.number, body)
        for item_field, value in fields.items():
            self._log("set_fields", item.number, item_field.value, value)

    @_write
    def set_marks(
        self,
        item: Item,
        marks: Mapping[Any, str | int | None],
        *,
        body: str | None = None,
        unchanged: ItemField | None = None,
    ) -> None:
        """Set or clear a job's marks in the Item's job record; a person's view keeps no record.
        With `body`, the same step writes the body too. `job_writes` keeps the body's entry, then
        one entry for each mark. A job's write when a person changed the field `unchanged` since
        the read raises."""
        operation = "roadmap.item.set_marks"
        issue = self._require_issue(item.number, operation)
        if unchanged is not None and self._writes_job_record:
            now = item_of(self._read(issue)).field_value(unchanged)
            read = self._written.get((item.number, unchanged), item.field_value(unchanged))
            require_unchanged(f"#{item.number}", unchanged, read, now, read, operation)
        self._require_same_body(issue, item, body, operation)
        self._relabel(issue, issue.labels, marks, body)
        self._log_body(item.number, body)
        for mark, value in marks.items():
            self._log("set_mark", item.number, mark.value, value)

    # ── Helpers ──

    def _require_same_body(
        self, issue: IssueRecord, item: Item, body: str | None, operation: str
    ) -> None:
        """Refuse a new `body` for `item` when the issue holds another text, as the GitHub store
        does (#11968)."""
        if body is not None:
            require_same_body(f"#{issue.number}", item.body, self._read(issue).body, operation)

    def _read(self, issue: IssueRecord) -> IssueRecord:
        """The issue as a read returns it: its record block taken out of the body and read."""
        name = f"#{issue.number}"
        body, held = split_record(issue.body, issue=name)
        own = _own_record(held, issue.number)
        update: dict[str, Any] = {
            "body": body,
            "job_record": decode_job_record(own, issue=name),
            "comments": len(self._roadmap.comments.get(issue.number, [])),
        }
        if held and not own:
            update["foreign_record"] = True
        return issue.model_copy(update=update)

    def _block(
        self, issue: IssueRecord, changes: Mapping[Any, str | None] | None = None
    ) -> str | None:
        """The issue's record block with `changes` made, or the block it holds when there are no
        changes; None when it holds none and there are none. A job writes the block as the GitHub
        store does (`record_block`, #7347): it replaces a block that was written for another
        issue. A person's view keeps the block as it is."""
        _, held = split_record(issue.body, issue=f"#{issue.number}")
        # Read by name: the fail-to-pass replay runs this module against a base tree whose
        # store has no `record_block`, and merges into each block.
        written = getattr(record_store, "record_block", None)
        if written is not None and self._writes_job_record:
            block: str | None = written(held, changes or {}, number=issue.number)
            return block
        if not held and not changes:
            return None
        return encode_job_record(held, changes or {})

    def _relabel(
        self,
        issue: IssueRecord,
        labels: tuple[str, ...],
        changes: Mapping[Any, str | None] | None = None,
        body: str | None = None,
    ) -> None:
        """Write `labels` to the issue and, as a job, `changes` to its record block, and `body` as
        the text before the block when given, recording a `labeled` or `unlabeled` change for
        each label added or removed."""
        update: dict[str, Any] = {"labels": labels}
        recorded = changes if self._writes_job_record else None
        if recorded or body is not None:
            held, _ = split_record(issue.body, issue=f"#{issue.number}")
            update["body"] = with_record(
                held if body is None else body, self._block(issue, recorded)
            )
        self._update_issue(issue, **update)
        for label in labels:
            if label not in issue.labels:
                self._record(ChangeKind.LABELED, issue.number, label=label)
        for label in issue.labels:
            if label not in labels:
                self._record(ChangeKind.UNLABELED, issue.number, label=label)

    def _closed_at(self, current: Milestone, state: object) -> dict[str, datetime | None]:
        """When an edit closes the milestone, now; when it reopens it, never; else unchanged."""
        if state is None or state == current.state:
            return {}
        return {"closed_at": self._roadmap.clock() if state == GitHubState.CLOSED else None}

    def _close(self, issue: IssueRecord, reason: CloseReason) -> None:
        """Close the issue for `reason` now, recording the close in its timeline and changes."""
        self._update_issue(
            issue,
            state=GitHubState.CLOSED,
            state_reason=reason.value,
            closed_at=self._roadmap.clock(),
        )
        self._count_completed(issue, 1)
        self._closure(issue.number, ChangeKind.CLOSED, reason.value)
        self._record(ChangeKind.CLOSED, issue.number)

    def _count_completed(self, issue: IssueRecord, step: int) -> None:
        """Move the count of closed sub-issues of the parent of `issue` by `step`, as GitHub does
        when a sub-issue closes or opens again. The `updated_at` of the parent stays."""
        parent = self._roadmap.issues.get(issue.parent) if issue.parent is not None else None
        if parent is not None:
            self._roadmap.issues[parent.number] = parent.model_copy(
                update={"sub_issues_completed": parent.sub_issues_completed + step}
            )

    def _update_issue(self, issue: IssueRecord, **changes: Any) -> None:
        """Write `changes` to the issue, which moves its `updated_at` to now, as any write to an
        issue on GitHub does, a comment included."""
        update = changes | {"updated_at": self._roadmap.clock()}
        self._roadmap.issues[issue.number] = self._roadmap.issues[issue.number].model_copy(
            update=update
        )

    def _rename(self, issue: IssueRecord, title: str, *, by_person: bool) -> None:
        """Change the title and record the rename on the timeline, with its actor: a person, or
        the App that writes titles (#5627)."""
        self._update_issue(issue, title=title)
        renamed = TitleRename(at=self._roadmap.clock(), by_person=by_person)
        self._roadmap.renames.setdefault(issue.number, []).append(renamed)

    def _closure(self, number: int, kind: ChangeKind, reason: str | None = None) -> None:
        closure = Closure(kind=kind, at=self._roadmap.clock(), reason=reason)
        self._roadmap.closures.setdefault(number, []).append(closure)

    def _require_issue(
        self, number: int, operation: str, *, pull_request: bool = False
    ) -> IssueRecord:
        self._drop_left(number)
        issue = self._roadmap.issues.get(number)
        if issue is None or (issue.pull_request and not pull_request):
            if number not in self._roadmap.logged_left:
                self._roadmap.logged_left.add(number)
                logger.warning(
                    "#%d is no issue of %s now. The store leaves it out.",
                    number,
                    self._roadmap.repo,
                )
            raise _not_an_issue(self._roadmap.repo, number, operation)
        return issue

    def _log_body(self, number: int, body: str | None) -> None:
        """Log the body a combined write carried, as `write_issue_body` logs its own."""
        if body is not None:
            self._log("write_issue_body", number, value=body)

    def _log(
        self,
        operation: str,
        number: int | None = None,
        key: str | None = None,
        value: str | None = None,
    ) -> None:
        if self._writes_job_record:
            self._roadmap.job_writes.append(JobWrite(operation, number, key, value))

    def _record(self, kind: ChangeKind, number: int, *, label: str | None = None) -> None:
        """Record a change as a poll reads it."""
        self._roadmap.changes.append(
            Change(
                kind=kind, number=number, actor=self._actor, at=self._roadmap.clock(), label=label
            )
        )

    def _retitle(self, old: str, new: str) -> None:
        """Show a renamed milestone's new title on its issues."""
        for issue in list(self._roadmap.issues.values()):
            if issue.milestone == old:
                self._update_issue(issue, milestone=new)

    def _counted(self, milestone: Milestone) -> Milestone:
        """The milestone with its open and closed issue counts, as GitHub reports them."""
        states = [
            issue.state
            for issue in self._roadmap.issues.values()
            if issue.milestone == milestone.title
        ]
        return milestone.model_copy(
            update={
                "open_issues": states.count(GitHubState.OPEN),
                "closed_issues": states.count(GitHubState.CLOSED),
            }
        )


__all__ = ["InMemoryRoadmapStore", "JobWrite"]


def _content_lines(text: str) -> list[str]:
    """The lines of `text` that are content: not blank, not a hidden marker or an HTML tag, not a
    heading, not a table rule, and not a fence (#6193)."""
    kept = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("<", "#", "```")) or set(stripped) <= set("|-: "):
            continue
        kept.append(line)
    return kept
