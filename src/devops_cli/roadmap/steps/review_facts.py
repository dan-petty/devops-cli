"""The facts that the step `review` reads of a bot pull request, and what its model reads (#5969).

`read_facts` reads the facts that the rules of `review.py` decide on, with no model: the check runs
of the head, the files of the diff since the merge base (the compare of the base branch and the
head), one GraphQL request for the unresolved review threads and for the merged pull requests of
the base branch since the merge base with the files that they share with the diff, the login that
last marked the pull request ready, the open
findings of the last plan comment of a plan, and the `tasks.md` of the change folder of a delivery
for `draft_readiness`. The text of the issue changed when its hash is not the hash that the stage
job recorded for the plan (`stage.text_hash`), and no Issue changed verdict answered that text yet
(`review.text`). The update time of an issue is no such fact: each label and each record write
moves it.

`read_case` reads what the model reads: the diff since the merge base, the Markdown files of the
change folder of the item at the head, the text of the issue, and the comments of persons with write
access on the issue (#12373). A person often corrects the issue or the plan there, and the
implement job reads that correction too. The comments of the Service do not go to a reviewer: they
hold the verdicts of earlier reviews.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import takewhile
from typing import TYPE_CHECKING, Any, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic.alias_generators import to_camel

from devops_cli.ai.client.structured import StructuredReply
from devops_cli.config.constants import (
    CONST_OPENSPEC_ARCHIVED_FOLDER_RE,
    CONST_OPENSPEC_CHANGE_FOLDER_RE,
    CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS,
)
from devops_cli.exceptions.git import GitHubUnreadError
from devops_cli.github.check_verdict import CheckVerdictSummary, read_check_runs
from devops_cli.github.rate_limiter import GRAPHQL_RATE_LIMIT_SELECTION
from devops_cli.github.repo_ref import RepoRef
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import plan_older_than_text
from devops_cli.roadmap.implement.implement_pull import Answer, ChangeFacts, Draft, DraftKind
from devops_cli.roadmap.item_comments import SectionForm, fit_comments, held_comments
from devops_cli.roadmap.pr_verdict import PullKind, pull_kind
from devops_cli.roadmap.stage.plan_state import plan_comment_of
from devops_cli.roadmap.stage.stage_change import safe_text
from devops_cli.roadmap.stage.stage_criteria import acceptance_criteria, one_line
from devops_cli.roadmap.steps.ready import draft_readiness
from devops_cli.roadmap.stores.store import (
    GitHubState,
    ImplementRecordKey,
    Item,
    RoadmapStore,
    StageRecordKey,
)
from devops_cli.roadmap.trust import trusted_replies
from devops_cli.security.sanitizer import mask_secrets

if TYPE_CHECKING:
    from devops_cli.github.client import GitHubClient, PullStatus

# The most characters of one text of the model in a comment, and the most evidence lines.
TEXT_CHARS: Final[int] = 600
EVIDENCE_LINES: Final[int] = 10
# The most files of the diff that the criterion check reads at the head.
_CRITERIA_FILES: Final[int] = 40
# The commits of the base branch that the read of the related work walks back to the merge base.
_HISTORY_DEPTH: Final[int] = 50
_PAGE: Final[int] = 100
# What the request of a reviewer says of the comments on the issue.
_COMMENTS_NOTE: Final[str] = (
    "The comments of persons with write access on the issue, oldest first. A later comment "
    "overrides an earlier one, the text of the issue and the plan."
)

_GRAPH_QUERY: Final[str] = f"""
query($owner: String!, $name: String!, $number: Int!, $base: String!) {{
  {GRAPHQL_RATE_LIMIT_SELECTION}
  repository(owner: $owner, name: $name) {{
    pullRequest(number: $number) {{
      reviewThreads(first: {_PAGE}) {{ nodes {{ isResolved isOutdated path line }} }}
      timelineItems(itemTypes: [READY_FOR_REVIEW_EVENT], last: 1) {{
        nodes {{ ... on ReadyForReviewEvent {{ actor {{ login }} }} }}
      }}
    }}
    ref(qualifiedName: $base) {{
      target {{
        ... on Commit {{
          history(first: {_HISTORY_DEPTH}) {{
            nodes {{
              oid
              associatedPullRequests(first: 1) {{
                nodes {{ number merged files(first: {_PAGE}) {{ nodes {{ path }} }} }}
              }}
            }}
          }}
        }}
      }}
    }}
  }}
}}
"""


def safe(text: str, limit: int = TEXT_CHARS) -> str:
    """A text of the model or of a comment as a comment of the step can hold it: secrets masked,
    on one line, with no ping, no link and no tag (`safe_text`), and at most `limit` characters."""
    return safe_text(mask_secrets(text))[:limit]


@dataclass(frozen=True)
class RelatedPull:
    """A pull request that merged into the base branch after the merge base of the reviewed pull
    request, and the files of the reviewed diff that it changed too."""

    number: int
    files: tuple[str, ...]


@dataclass(frozen=True)
class ReviewFacts:
    """The facts of a pull request that the rules read. `item_number` is the item of its branch,
    `own_plan` the plan pull request of the item (`stage.pr`), `text_changed` whether the text of
    the item is not the text that the plan came from, `folder` the change folder of the item in the
    diff, `findings` the open findings of the last plan comment, `threads` the place of each
    unresolved review thread, `incomplete` the reason of `draft_readiness` when it refuses, and
    `ready_by` the login that last marked the pull request ready for review, or None, and
    `unmapped` the acceptance criteria of the issue that no file of the diff names (#5521)."""

    pull: int
    kind: PullKind
    head: str
    item_number: int
    labels: tuple[str, ...] = ()
    mergeable: bool | None = True
    mergeable_state: str = "clean"
    checks: CheckVerdictSummary | None = None
    item_open: bool = True
    text_changed: bool = False
    own_plan: int | None = None
    files: tuple[str, ...] = ()
    folder: str | None = None
    related: tuple[RelatedPull, ...] = ()
    related_truncated: bool = False
    findings: tuple[str, ...] = ()
    threads: tuple[str, ...] = ()
    incomplete: str | None = None
    ready_by: str | None = None
    unmapped: tuple[str, ...] = ()


class ReplyVerdict(StrEnum):
    """The verdicts that the model may give, from the weakest to the strongest. The kind of the pull
    request picks the discard."""

    MERGEABLE = "mergeable"
    NEEDS_FIX = "needs_fix"
    DISCARD = "discard"
    ISSUE_CHANGED = "issue_changed"


class Reviewer(StrEnum):
    """One of the two reviewers of a pull request (#5521). Each one is a model call of its own,
    with its own prompt and its own task, and neither gets the reply of the other. `ISSUE` checks
    the change against the issue and the plan, and `DEFECTS` looks for defects of the change."""

    ISSUE = "issue"
    DEFECTS = "defects"


class ReplyEvidence(StructuredReply):
    """One place of the diff that the verdict of the model rests on."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(max_length=300, description="A file of the diff, as the diff names it")
    line: int | None = Field(default=None, ge=1, description="The line in the new file, if any")
    note: str = Field(max_length=300, description="What this place shows, in one sentence")


class ReviewReply(StructuredReply):
    """The structured reply of the model of the task `review`."""

    model_config = ConfigDict(extra="forbid")

    verdict: ReplyVerdict = Field(description="The one verdict of the pull request")
    reason: str = Field(
        min_length=1, max_length=TEXT_CHARS, description="Why, in at most three sentences"
    )
    evidence: list[ReplyEvidence] = Field(
        default_factory=list,
        max_length=EVIDENCE_LINES,
        description="The places of the diff that show the reason; a discard needs at least one",
    )


class SettledEvidence(ReplyEvidence):
    """One statement of a review, at a file of the diff. Its note also holds the place
    that a run with tools read and the effect, so it may be as long as a text of a comment."""

    note: str = Field(max_length=TEXT_CHARS, description="The statement, its place and its effect")


class SettledReply(BaseModel):
    """The reply of a reviewer after the confirm run (`review_confirm`). No model gets
    this schema: it is a model apart from `ReviewReply`, so the schema that a reviewer gets keeps
    its limits."""

    model_config = ConfigDict(extra="forbid")

    verdict: ReplyVerdict
    reason: str = Field(min_length=1, max_length=TEXT_CHARS)
    evidence: list[SettledEvidence] = Field(default_factory=list, max_length=EVIDENCE_LINES)


@dataclass(frozen=True)
class ReviewCase:
    """What the model reads: the kind and the title of the pull request, the text of the issue,
    the plan, the diff since the merge base, the files of the diff, the merged related work, and the
    comments of persons on the issue, which are empty when it has none."""

    kind: PullKind
    pull: int
    title: str
    issue: str
    plan: str
    diff: str
    files: tuple[str, ...]
    related: tuple[RelatedPull, ...] = ()
    unnamed_criteria: tuple[str, ...] = ()
    comments: str = ""


# ── The GraphQL read ─────────────────────────────────────────────────────────────────────────


class _Answered(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, validate_by_name=True, frozen=True)


class _Path(_Answered):
    path: str


class _Paths(_Answered):
    nodes: list[_Path] = Field(default_factory=list)


class _Associated(_Answered):
    number: int
    merged: bool = False
    files: _Paths = Field(default_factory=_Paths)


class _AssociatedPage(_Answered):
    nodes: list[_Associated] = Field(default_factory=list)


class _Commit(_Answered):
    oid: str
    associated_pull_requests: _AssociatedPage = Field(default_factory=_AssociatedPage)


class _Commits(_Answered):
    nodes: list[_Commit] = Field(default_factory=list)


class _History(_Answered):
    history: _Commits = Field(default_factory=_Commits)


class _Ref(_Answered):
    target: _History | None = None


class _Thread(_Answered):
    is_resolved: bool = False
    is_outdated: bool = False
    path: str = ""
    line: int | None = None


class _Threads(_Answered):
    nodes: list[_Thread] = Field(default_factory=list)


class _Actor(_Answered):
    login: str = ""


class _ReadyEvent(_Answered):
    actor: _Actor | None = None


class _ReadyEvents(_Answered):
    nodes: list[_ReadyEvent] = Field(default_factory=list)


class _Pull(_Answered):
    review_threads: _Threads = Field(default_factory=_Threads)
    timeline_items: _ReadyEvents = Field(default_factory=_ReadyEvents)


class _Repository(_Answered):
    pull_request: _Pull | None = None
    ref: _Ref | None = None


class _Data(_Answered):
    repository: _Repository | None = None


class _GraphAnswer(_Answered):
    data: _Data | None = None
    errors: list[dict[str, Any]] = Field(default_factory=list)


@dataclass(frozen=True)
class _Graph:
    threads: tuple[str, ...]
    related: tuple[RelatedPull, ...]
    truncated: bool
    ready_by: str | None = None


def _read_graph(
    client: GitHubClient, ref: RepoRef, pull: int, base: str, merge_base: str, files: set[str]
) -> _Graph:
    """The unresolved review threads of the pull request, and the merged pull requests of the base
    branch after `merge_base` that share a file with `files`, from one GraphQL request. A merge
    base that is not in the last `_HISTORY_DEPTH` commits of the base branch makes the list
    `truncated`."""
    variables = {"owner": ref.owner, "name": ref.name, "number": pull, "base": f"refs/heads/{base}"}
    try:
        answer = _GraphAnswer.model_validate(client.graphql(_GRAPH_QUERY, variables))
    except ValidationError as exc:
        raise GitHubUnreadError(
            f"GitHub's answer to the review read of pull request #{pull} is no answer: "
            f"{exc.error_count()} invalid field(s)",
            details={"pull": pull},
        ) from exc
    repository = answer.data.repository if answer.data else None
    if answer.errors or repository is None:
        raise GitHubUnreadError(
            f"GitHub refused the review read of pull request #{pull}",
            details={"pull": pull, "errors": len(answer.errors)},
        )
    nodes = repository.pull_request.review_threads.nodes if repository.pull_request else []
    threads = tuple(
        f"{thread.path}:{thread.line}" if thread.line else thread.path
        for thread in nodes
        if not thread.is_resolved and not thread.is_outdated
    )
    events = repository.pull_request.timeline_items.nodes if repository.pull_request else []
    actors = [event.actor.login for event in events if event.actor and event.actor.login]
    ready_by = actors[-1] if actors else None
    target = repository.ref.target if repository.ref else None
    related: list[RelatedPull] = []
    for commit in target.history.nodes if target else []:
        if commit.oid == merge_base:
            return _Graph(threads, tuple(related), truncated=False, ready_by=ready_by)
        for merged in commit.associated_pull_requests.nodes:
            shared = tuple(sorted(files & {node.path for node in merged.files.nodes}))
            if merged.merged and merged.number != pull and shared:
                related.append(RelatedPull(merged.number, shared))
    return _Graph(threads, tuple(related), truncated=True, ready_by=ready_by)


# ── The facts ────────────────────────────────────────────────────────────────────────────────


def issue_of_path(path: str) -> int | None:
    """The issue of the change folder that `path` is in, active or archived; None for a path
    outside a change folder."""
    for pattern in (CONST_OPENSPEC_ARCHIVED_FOLDER_RE, CONST_OPENSPEC_CHANGE_FOLDER_RE):
        if match := re.fullmatch(pattern, path):
            return int(match.group("issue"))
    return None


def _change_folder(files: Sequence[str], issue: int) -> tuple[str | None, bool]:
    """The change folder of `issue` that the diff holds, archived first, and whether it is the
    archived one: `openspec/changes/archive/<date>-<name>` or `openspec/changes/<name>`."""
    for pattern, depth in (
        (CONST_OPENSPEC_ARCHIVED_FOLDER_RE, 4),
        (CONST_OPENSPEC_CHANGE_FOLDER_RE, 3),
    ):
        for path in files:
            match = re.fullmatch(pattern, path)
            if match and int(match.group("issue")) == issue:
                return "/".join(path.split("/")[:depth]), depth == 4
    return None, False


# One line of the open findings of a plan comment: "- <severity> `<type>` at <place>: <problem>",
# with ' Evidence: "<quote>"' after the problem when the finding has a quote. A line that a release
# before #5411 wrote has no severity and reads as a major finding.
_FINDING_LINE: Final[re.Pattern[str]] = re.compile(
    r"- (?:(?P<severity>[a-z]+) )?`(?P<type>[a-z_]+)` at .+?: "
    r'(?P<problem>.+?)(?: Evidence: ".*")?'
)


def open_findings_of(body: str) -> tuple[str, ...]:
    """The open findings that the plan comment `body` lists first, as `<severity> `<type>`:
    <problem>`: the lines of the section that the plan comment of the stage job wrote (#3264). Its first
    sentence finds the section, so a comment written before the rename of the label still reads.
    A comment with no such section gives none, and a line of another form is left out."""
    heading = MESSAGES.roadmap.stage_comment_open_findings.split("{findings}")[0].strip()
    _, found, rest = body.partition(heading.partition(". ")[0] + ".")
    if not found:
        return ()
    lines = takewhile(
        lambda line: line.startswith("- "), rest.partition("\n")[2].lstrip("\n").splitlines()
    )
    return tuple(
        safe(f"{match['severity'] or 'major'} `{match['type']}`: {match['problem']}", 300)
        for line in lines
        if (match := _FINDING_LINE.fullmatch(line))
    )


def _plan_findings(store: RoadmapStore, item: int, pull: int) -> tuple[str, ...]:
    """The open findings of the last plan comment of the item that names `pull`."""
    return open_findings_of(plan_comment_of(trusted_replies(store.comments_on(item)), pull))


def pull_kind_of(item: Item, pull: int, title: str) -> PullKind:
    """A delivery when the item records `pull` as its delivery, a plan when it records it as its
    plan, else the kind of the title."""
    record = item.job_record
    if record.get(ImplementRecordKey.PR) == str(pull):
        return PullKind.DELIVERY
    if record.get(StageRecordKey.PR) == str(pull):
        return PullKind.PLAN
    return pull_kind(title)


def record_number(item: Item, key: StageRecordKey | ImplementRecordKey) -> int | None:
    """The number that the record of `item` holds at `key`, or None."""
    value = item.job_record.get(key) or ""
    return int(value) if value.isdigit() else None


def _incomplete(
    client: GitHubClient,
    repo: str,
    status: PullStatus,
    item: Item,
    kind: PullKind,
    folder: tuple[str | None, bool],
) -> str | None:
    """The reason of `draft_readiness` when it refuses the pull request, judged with no checks."""
    path, archived = folder
    change = None
    if kind is PullKind.DELIVERY and path is not None:
        tasks = client.get_file_at(repo, f"{path}/tasks.md", status.head_sha) or ""
        change = ChangeFacts(archived=archived, tasks_text=tasks)
    draft = Draft(
        kind=DraftKind.STAGE_PLAN if kind is PullKind.PLAN else DraftKind.IMPLEMENT,
        pull=status,
        item=item,
        change=change,
    )
    readiness = draft_readiness(draft)
    return str(readiness.reason) if readiness.answer is Answer.REFUSE else None


def _names_criteria(path: str) -> bool:
    """Whether a file of the diff can name a criterion: a Markdown file of the plan or the specs
    under `openspec/`, or a Python test under `tests/`."""
    return (path.startswith("openspec/") and path.endswith(".md")) or (
        path.startswith("tests/") and path.endswith(".py")
    )


def unmapped_criteria(
    client: GitHubClient,
    repo: str,
    status: PullStatus,
    item: Item,
    kind: PullKind,
    files: Sequence[str],
) -> tuple[str, ...]:
    """The acceptance criteria of the issue of a delivery that no file of the diff names, in the
    order of the issue (#5521). A file names a criterion when its text holds the text of the
    criterion with white space folded and case ignored. A plan is not checked: the stage job
    checks its `## Criteria`."""
    if kind is not PullKind.DELIVERY:
        return ()
    criteria = acceptance_criteria(item.body)
    if not criteria:
        return ()
    named = [path for path in files if _names_criteria(path)][:_CRITERIA_FILES]
    text = one_line(
        "\n".join(client.get_file_at(repo, path, status.head_sha) or "" for path in named)
    ).casefold()
    return tuple(each for each in criteria if one_line(each).casefold() not in text)


def read_facts(
    store: RoadmapStore, repo: str, pull: int, status: PullStatus, item: Item
) -> ReviewFacts:
    """The facts of pull request `pull` of `status`, as the module text says."""
    client = get_github_session().client
    ref = RepoRef(repo)
    kind = pull_kind_of(item, pull, status.title)
    checks = read_check_runs(ref.owner, ref.name, status.head_sha)
    compared = client.get_compare_files(repo, status.base_ref, status.head_sha)
    files = tuple(changed.filename for changed in compared.files)
    graph = _read_graph(client, ref, pull, status.base_ref, compared.merge_base, set(files))
    folder = _change_folder(files, item.number)
    return ReviewFacts(
        pull=pull,
        kind=kind,
        head=status.head_sha,
        item_number=item.number,
        labels=status.labels,
        mergeable=status.mergeable,
        mergeable_state=status.mergeable_state,
        checks=checks,
        item_open=item.state is GitHubState.OPEN,
        text_changed=plan_older_than_text(item),
        own_plan=record_number(item, StageRecordKey.PR),
        files=files,
        folder=folder[0],
        related=graph.related,
        related_truncated=graph.truncated,
        findings=_plan_findings(store, item.number, pull) if kind is PullKind.PLAN else (),
        threads=graph.threads,
        incomplete=_incomplete(client, repo, status, item, kind, folder),
        ready_by=graph.ready_by,
        unmapped=unmapped_criteria(client, repo, status, item, kind, files),
    )


def _comments(store: RoadmapStore, number: int) -> str:
    """The comments of persons with write access on the issue, oldest first, as one text."""
    held = [comment for comment in held_comments(store.comments_on(number)) if comment.by_person]
    form = SectionForm(note=_COMMENTS_NOTE)
    return form.text(fit_comments(held, CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS, form))


def read_case(
    store: RoadmapStore, repo: str, status: PullStatus, item: Item, facts: ReviewFacts
) -> ReviewCase:
    """What the model reads, as the module text says."""
    client = get_github_session().client
    diff = client.get_compare_diff(repo, status.base_ref, status.head_sha)
    folder = f"{facts.folder}/" if facts.folder else None
    plan_files = [
        path
        for path in facts.files
        if folder is not None and path.startswith(folder) and path.endswith(".md")
    ]
    plan = "\n\n".join(
        f"=== {path} ===\n{client.get_file_at(repo, path, status.head_sha) or ''}"
        for path in plan_files
    )
    return ReviewCase(
        kind=facts.kind,
        pull=facts.pull,
        title=status.title,
        issue=f"#{item.number} {item.title}\n\n{item.body}",
        plan=plan,
        diff=diff,
        files=facts.files,
        related=facts.related,
        unnamed_criteria=facts.unmapped,
        comments=_comments(store, item.number),
    )


__all__ = [
    "EVIDENCE_LINES",
    "TEXT_CHARS",
    "RelatedPull",
    "ReplyEvidence",
    "ReplyVerdict",
    "ReviewCase",
    "ReviewFacts",
    "ReviewReply",
    "Reviewer",
    "SettledEvidence",
    "SettledReply",
    "issue_of_path",
    "pull_kind_of",
    "read_case",
    "read_facts",
    "record_number",
    "safe",
]
