"""The inbox: what waits for an agent or a person on the roadmap (#2915, #8248).

`read_inbox` reads the open issues, the open pull requests, the labels of the repository and
`.github/labels.yml`, the folders under `openspec/changes/` of the default branch, and returns
the lines that an agent or a person clears, with the number, the age and the one step that clears
each. It writes nothing and calls no model. It never reads every issue: a closed item holds no
`status/*` and no `owner/*` label, because the row `implement` of the Service removes them
(`status_sync.clear_closed_issues`, #4660), so the open ones are enough.

**The jobs' lines**, in the order of the gates (docs/ROADMAP_WORKFLOW.md): ready plan pull
requests (G1), ready implementation pull requests (G2), the release pull request (G3), items in
`status/blocked` with their cause, New items that wait on a person in refine (one line for each,
from the job record and the refine section of the body, #3483, #8478), New items with an unapplied
split, New items with a covering tool that refine decided on (#3494, #8248), New items whose
refine job failed at the try limit (#3632), Ready items whose stage job failed, which the stage job
takes again when the wait of the failure class ends (#2968), drafts of jobs, old claims, labels
that the repository lacks, the Planned queue when it is at the limit of the stage job (#3487),
and the active change folders of the default branch whose issue is not an open item (#8471). A
pull request is a job's when the job record of an open item names it: `implement.pr` makes it an
implementation, `stage.pr` a plan, and `implement.pr` wins because a staged branch keeps one pull
request through both jobs. A draft of a job is listed when it is older than
`roadmap.inbox.draft_days`, or when a check run of its head commit failed. A pull request that a
runner Job holds is not listed: the Job pushes to it. The release pull request is the open one
whose head branch starts with the prefix of release-please.

**The cluster's lines** come from the caller, because this module reads GitHub only: the image
digests that Argo CD has not rolled, class `digest` (`inbox_digest.py`, #4832).

**The people's lines** are every other open pull request, so a person's own pull requests are
apart from the jobs'. A draft is marked as a draft. The open owner question of an item (#3077)
joins them: its job record holds `owner_question.hash` and no `owner_question.answer`, and the
comment that answers it clears the line.

**Age.** The time since the last update of the pull request or the issue. For a claim it is the
time since the newest update of the issue and of each open pull request on a branch that names
the issue (`<type>/<issue>-<slug>`). The inbox shows an old claim and never removes it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Final

from devops_cli.config.constants import (
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_ROADMAP_AGENT_RESULT_MARKER,
    CONST_ROADMAP_AGENT_RESULT_SEARCH,
    CONST_ROADMAP_AGENT_RETENTION_DAYS,
    CONST_ROADMAP_IMPLEMENT_RETRY_COMMENT,
    CONST_ROADMAP_INBOX_CLAIM_DAYS,
    CONST_ROADMAP_INBOX_LABEL_NAMES,
    CONST_ROADMAP_LABELS_PATH,
    CONST_ROADMAP_RELEASE_BRANCH_PREFIX,
    CONST_ROADMAP_STATUS_BLOCKED,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.exceptions.git import GitHubFileNotFoundError, GitHubNotAnIssueError
from devops_cli.git.branch_form import issue_of_branch
from devops_cli.git.operations import read_file_at_revision
from devops_cli.github.labels import diff_labels
from devops_cli.github.metrics import StalledItem
from devops_cli.github.repo_ref import RepoRef
from devops_cli.lang import MESSAGES
from devops_cli.output import format_duration
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.follow import follow_command
from devops_cli.roadmap.inbox_kind import COUNTED_KINDS, InboxKind
from devops_cli.roadmap.intake.intake_flag import flag_holds, recorded_flag
from devops_cli.roadmap.planned import active_folders, planned_count, planned_limit_priorities
from devops_cli.roadmap.pull_labels import declared_specs
from devops_cli.roadmap.refine.refine import NextStep, agent_commands, cycle_text
from devops_cli.roadmap.status_sync import job_holds
from devops_cli.roadmap.stop_state import StopState, stop_state_of
from devops_cli.roadmap.stores.store import (
    GitHubState,
    ImplementRecordKey,
    Item,
    OpenPull,
    OwnerQuestionRecordKey,
    RefineRecordKey,
    RoadmapStore,
    StageRecordKey,
)
from devops_cli.roadmap.task_due import task_cycles, task_wait
from devops_cli.telemetry.instruments import ROADMAP_INBOX_ITEMS, emit

# The kinds whose lines wait on a person: they go in the people's list, apart from the jobs'.
_PEOPLE_KINDS: Final[tuple[InboxKind, ...]] = (InboxKind.PERSON, InboxKind.OWNER)


@dataclass(frozen=True)
class InboxLine:
    """One thing that waits for a person: what it is, the number of its issue or pull request
    (None when it has none), the time since its last update (None when GitHub gave none), what
    it is about, and the one command or action that clears it. `item` is the number of the item
    that the line names, and None when the number is a pull request's (#3076)."""

    kind: InboxKind
    number: int | None
    age: timedelta | None
    subject: str
    clear: str
    old_days: int | None = None
    item: int | None = None


@dataclass(frozen=True)
class Inbox:
    """The lines of the jobs and the repository, in the order of the gates, and the lines of the
    pull requests of people and agents. Within a kind the oldest line comes first."""

    jobs: tuple[InboxLine, ...]
    people: tuple[InboxLine, ...]


def _recorded_number(text: str | None) -> int | None:
    return int(text) if text is not None and text.isdecimal() else None


def _named_pulls(items: Iterable[Item]) -> dict[int, InboxKind | None]:
    """The pull requests that the job record of an item names, by number: the kind they have as
    a job's, or None when a runner Job holds the item. A stage pull request is a plan, and an
    implement pull request is an implementation and wins for the same number."""
    named: dict[int, InboxKind | None] = {}
    for item in items:
        held = job_holds(item)
        for key, kind in (
            (StageRecordKey.PR, InboxKind.PLAN),
            (ImplementRecordKey.PR, InboxKind.IMPLEMENT),
        ):
            number = _recorded_number(item.job_record.get(key))
            if number is not None:
                named[number] = None if held else kind
    return named


def _pull_kind(pull: OpenPull, named: Mapping[int, InboxKind | None]) -> InboxKind | None:
    """The kind of the line of `pull`, or None when no line shows it: a draft of the release, or
    a pull request that a runner Job holds. A draft of a job is `InboxKind.DRAFT` (#3494)."""
    if pull.head_ref.startswith(CONST_ROADMAP_RELEASE_BRANCH_PREFIX):
        return None if pull.draft else InboxKind.RELEASE
    if pull.number not in named:
        return InboxKind.PERSON
    kind = named[pull.number]
    if kind is None:
        return None
    return InboxKind.DRAFT if pull.draft else kind


def _failing_drafts(
    store: RoadmapStore, pulls: Sequence[OpenPull], named: Mapping[int, InboxKind | None]
) -> frozenset[int]:
    """The numbers of the drafts of jobs whose head commit has a check that failed in its latest
    run (#5383). Only the drafts of jobs are read, one check-run read for each (#3494)."""
    return frozenset(
        pull.number
        for pull in pulls
        if _pull_kind(pull, named) is InboxKind.DRAFT and store.failed_checks(pull.head_sha)
    )


def _draft_line(pull: OpenPull, repo: str, now: datetime, *, failed: bool, days: int) -> InboxLine:
    """The line of a draft of a job: its failed check when one failed, else its age (#3494)."""
    texts = MESSAGES.roadmap
    key = "draft_failed" if failed else "draft_old"
    subject = texts.inbox_subjects[key].format(title=pull.title, days=days)
    clear = texts.inbox_clears[key].format(number=pull.number, repo=repo)
    return InboxLine(InboxKind.DRAFT, pull.number, _age(now, pull.updated_at), subject, clear)


def _age(now: datetime, moment: datetime | None) -> timedelta | None:
    return None if moment is None else now - moment


def _pull_line(pull: OpenPull, kind: InboxKind, repo: str, now: datetime) -> InboxLine:
    texts = MESSAGES.roadmap
    clear_key = kind.value
    if kind is InboxKind.PERSON:
        clear_key = "person_draft" if pull.draft else "person_ready"
    subject = texts.inbox_subjects["draft" if pull.draft else "pull"].format(title=pull.title)
    clear = texts.inbox_clears[clear_key].format(url=pull.url, number=pull.number, repo=repo)
    return InboxLine(kind, pull.number, _age(now, pull.updated_at), subject, clear)


def _pull_lines(
    pulls: Iterable[OpenPull],
    named: Mapping[int, InboxKind | None],
    failing: frozenset[int],
    repo: str,
    now: datetime,
    draft_days: int,
) -> list[InboxLine]:
    """The lines of the pull requests. A draft of a job has a line when a check run of its head
    commit failed, or when it is older than `draft_days` (#3494)."""
    lines: list[InboxLine] = []
    for pull in pulls:
        kind = _pull_kind(pull, named)
        if kind is None:
            continue
        if kind is not InboxKind.DRAFT:
            lines.append(_pull_line(pull, kind, repo, now))
        elif pull.number in failing or now - pull.updated_at > timedelta(days=draft_days):
            lines.append(
                _draft_line(pull, repo, now, failed=pull.number in failing, days=draft_days)
            )
    return lines


def _blocked_line(item: Item, repo: str, now: datetime) -> InboxLine:
    """The line of a blocked item with its cause: the state of the stop that stopped it, else the
    items that refine says it waits for, else the words that no cause is recorded."""
    texts = MESSAGES.roadmap
    state = stop_state_of(item)
    blockers = item.job_record.get(RefineRecordKey.BLOCKED_BY)
    if state is not None:
        subject, clear = _stop_texts(item, state)
    else:
        key = "blocked_by" if blockers else "no_cause"
        subject = texts.inbox_subjects[key].format(title=item.title, blockers=blockers)
        clear = texts.inbox_clears["blocked"].format(number=item.number, repo=repo)
    return InboxLine(
        InboxKind.BLOCKED,
        item.number,
        _age(now, item.updated_at),
        subject,
        clear,
        item=item.number,
    )


def _stop_texts(item: Item, state: StopState) -> tuple[str, str]:
    """The subject and the clear text of the line of a stopped item (#3648): the step, the class
    of the failure, and the action left beside the retry comment. A class or an action that the
    record does not hold says so."""
    texts = MESSAGES.roadmap
    if state.failure_class:
        subject = texts.inbox_subjects["stopped"].format(
            title=item.title, step=state.step, failure_class=state.failure_class
        )
    else:
        subject = texts.inbox_subjects["stopped_no_class"].format(title=item.title, step=state.step)
    if state.action_left:
        clear = texts.inbox_clears["stopped"].format(
            retry=CONST_ROADMAP_IMPLEMENT_RETRY_COMMENT,
            number=item.number,
            action=state.action_left,
        )
    else:
        clear = texts.inbox_clears["stopped_no_action"].format(
            retry=CONST_ROADMAP_IMPLEMENT_RETRY_COMMENT, number=item.number
        )
    return subject, clear


def _blocked_lines(items: Iterable[Item], repo: str, now: datetime) -> list[InboxLine]:
    return [
        _blocked_line(item, repo, now)
        for item in items
        if item.status == CONST_ROADMAP_STATUS_BLOCKED
    ]


def refine_wait_on_person(item: Item) -> InboxKind | None:
    """`InboxKind.REFINE` when the job record of the open New non-tracker `item` says that refine
    waits on a person, else None: the last round left a question or a suspected block for a person,
    or the stage job returned the item twice on the same body (#3483, #6446). The record is the
    whole read, so a reply since the round shows only after the next round. A record that holds
    `refine.section_hash` gives no line while the refine section does not hash as it, because the
    next round reads that section and no act of a person ends that wait (#8478)."""
    if not _open_new_refine_item(item):
        return None
    record = item.job_record
    section_hash = record.get(RefineRecordKey.SECTION_HASH)
    if section_hash is not None and body_hashes(item.body)[1] != section_hash:
        return None
    if record.get(RefineRecordKey.NEXT_STEP) == NextStep.PERSON.value:
        return InboxKind.REFINE
    returned = record.get(RefineRecordKey.RETURNED_BODY_HASH)
    if returned is not None and returned == record.get(RefineRecordKey.BODY_HASH):
        return InboxKind.REFINE
    return None


def _refine_lines(items: Iterable[Item], repo: str, now: datetime) -> list[InboxLine]:
    """One line for each open New item that waits on a person in refine."""
    texts = MESSAGES.roadmap
    lines: list[InboxLine] = []
    for item in items:
        if refine_wait_on_person(item) is None:
            continue
        returned = item.job_record.get(RefineRecordKey.NEXT_STEP) != NextStep.PERSON.value
        subject = texts.inbox_subjects["refine_returned" if returned else "refine"].format(
            title=item.title
        )
        clear = texts.inbox_clears["refine"].format(number=item.number, repo=repo)
        lines.append(
            InboxLine(
                InboxKind.REFINE,
                item.number,
                _age(now, item.updated_at),
                subject,
                clear,
                item=item.number,
            )
        )
    return lines


def _open_new_refine_item(item: Item) -> bool:
    """Whether `item` is an open New non-tracker item handled by refine (#6446)."""
    return (
        item.state is GitHubState.OPEN
        and item.status == CONST_ROADMAP_STATUS_NEW
        and not item.is_tracker
        and not item.is_task
    )


def _split_lines(items: Iterable[Item], now: datetime) -> list[InboxLine]:
    """One line for each open New non-tracker item whose refine next step is a split, which no
    person has applied yet (#3494, #6446)."""
    texts = MESSAGES.roadmap
    return [
        InboxLine(
            InboxKind.SPLIT,
            item.number,
            _age(now, item.updated_at),
            texts.inbox_subjects["split"].format(title=item.title),
            texts.inbox_clears["split"].format(number=item.number),
            item=item.number,
        )
        for item in items
        if _open_new_refine_item(item)
        and item.job_record.get(RefineRecordKey.NEXT_STEP) == NextStep.SPLIT.value
    ]


def _alternatives_lines(items: Iterable[Item], now: datetime) -> list[InboxLine]:
    """One line for each open New non-tracker item whose refine round decided on a covering tool
    (#3494, #6446, #8248). The line names the tool that the round recorded."""
    texts = MESSAGES.roadmap
    lines: list[InboxLine] = []
    for item in items:
        tool = item.job_record.get(RefineRecordKey.ALTERNATIVES_ASKED)
        if not _open_new_refine_item(item) or not tool:
            continue
        subject = texts.inbox_subjects["alternatives"].format(title=item.title, tool=tool)
        clear = texts.inbox_clears["alternatives"].format(number=item.number)
        lines.append(
            InboxLine(
                InboxKind.ALTERNATIVES,
                item.number,
                _age(now, item.updated_at),
                subject,
                clear,
                item=item.number,
            )
        )
    return lines


def _task_lines(items: Sequence[Item], repo: str, now: datetime) -> list[InboxLine]:
    """One line for each task item that the task job does not take before a person acts
    (`task_wait`, `task_cycles`, #11368)."""
    texts = MESSAGES.roadmap
    cycles = task_cycles(items)
    lines: list[InboxLine] = []
    for item in items:
        cycle = cycles.get(item.number)
        kind = "task_cycle" if cycle is not None else task_wait(item)
        if kind is None:
            continue
        subject = texts.inbox_subjects[kind].format(title=item.title, cycle=cycle_text(cycle or ()))
        clear = texts.inbox_clears[kind].format(number=item.number, repo=repo)
        age = _age(now, item.updated_at)
        lines.append(InboxLine(InboxKind.TASK, item.number, age, subject, clear, item=item.number))
    return lines


def _failed_lines(items: Iterable[Item], repo: str, now: datetime) -> list[InboxLine]:
    """One line for each open New item whose refine job failed as often as the limit allows
    (#3632). The line names the checks, the tries and the last error, and asks no question."""
    texts = MESSAGES.roadmap
    lines: list[InboxLine] = []
    for item in items:
        record = item.job_record
        if not _open_new_refine_item(item) or (
            record.get(RefineRecordKey.NEXT_STEP) != NextStep.FAILED.value
        ):
            continue
        subject = texts.inbox_subjects["failed"].format(
            title=item.title,
            checks=record.get(RefineRecordKey.FAILED_CHECK) or "",
            tries=record.get(RefineRecordKey.TRIES) or "",
            error=record.get(RefineRecordKey.FAILURE) or texts.refine_failure_form,
        )
        clear = texts.inbox_clears["failed"].format(number=item.number, repo=repo)
        lines.append(
            InboxLine(
                InboxKind.FAILED,
                item.number,
                _age(now, item.updated_at),
                subject,
                clear,
                item=item.number,
            )
        )
    return lines


def _stage_retry_lines(items: Iterable[Item], repo: str, now: datetime) -> list[InboxLine]:
    """One line for each open Ready item whose stage job failed with a class (#2968). The stage
    job takes the item again when the wait of the class ends, so the line asks nothing of a
    person. An item that a person moved back to New keeps the class of its last failure with no
    line: the stage job holds it by that class, not by a retry that a person waits for."""
    texts = MESSAGES.roadmap
    lines: list[InboxLine] = []
    for item in items:
        failed_class = item.job_record.get(StageRecordKey.FAILED_CLASS)
        if item.status != CONST_ROADMAP_STATUS_READY or not failed_class:
            continue
        subject = texts.inbox_subjects["stage_retry"].format(
            title=item.title, failure_class=failed_class
        )
        clear = texts.inbox_clears["stage_retry"].format(number=item.number, repo=repo)
        lines.append(
            InboxLine(
                InboxKind.STAGE_RETRY, item.number, _age(now, item.updated_at), subject, clear
            )
        )
    return lines


def _duplicate_flag_lines(items: Iterable[Item], repo: str, now: datetime) -> list[InboxLine]:
    """One line for each open item that intake flagged as fixed before (#5509), when the hold of
    the stage job ended and the item holds no plan yet. An agent reviews the flag: the line asks no
    person."""
    texts = MESSAGES.roadmap
    lines: list[InboxLine] = []
    for item in items:
        flag = recorded_flag(item)
        if (
            flag is None
            or flag_holds(item, now) is not None
            or item.job_record.get(StageRecordKey.PR)
        ):
            continue
        subject = texts.inbox_subjects["duplicate_flag"].format(
            title=item.title, flagged=flag.number
        )
        clear = texts.inbox_clears["duplicate_flag"].format(
            number=item.number, repo=repo, flagged=flag.number
        )
        lines.append(
            InboxLine(
                InboxKind.DUPLICATE_FLAG,
                item.number,
                _age(now, flag.time),
                subject,
                clear,
                item=item.number,
            )
        )
    return lines


def _owner_lines(items: Iterable[Item], repo: str, now: datetime) -> list[InboxLine]:
    """One line for each open non-tracker item whose job record holds an owner question that no
    trusted reply answered (#3077, #6446). The open frame is the marker of the wait, so no status
    label is added, and the comment that answers it clears the line."""
    texts = MESSAGES.roadmap
    lines: list[InboxLine] = []
    for item in items:
        record = item.job_record
        if (
            item.is_tracker
            or not record.get(OwnerQuestionRecordKey.HASH)
            or record.get(OwnerQuestionRecordKey.ANSWER)
        ):
            continue
        subject = texts.inbox_subjects["owner"].format(
            title=item.title, question=record.get(OwnerQuestionRecordKey.TEXT) or ""
        )
        clear = texts.inbox_clears["owner"].format(number=item.number, repo=repo)
        lines.append(
            InboxLine(
                InboxKind.OWNER,
                item.number,
                _age(now, item.updated_at),
                subject,
                clear,
                item=item.number,
            )
        )
    return lines


def _activity(item: Item, pulls: Sequence[OpenPull]) -> datetime | None:
    """The newest update of the issue of `item` and of each open pull request on a branch that
    names the issue."""
    moments = [item.updated_at]
    moments += [pull.updated_at for pull in pulls if issue_of_branch(pull.head_ref) == item.number]
    return max((moment for moment in moments if moment is not None), default=None)


def _claim_lines(
    items: Iterable[Item], pulls: Sequence[OpenPull], repo: str, now: datetime
) -> list[InboxLine]:
    texts = MESSAGES.roadmap
    limit = timedelta(days=CONST_ROADMAP_INBOX_CLAIM_DAYS)
    lines: list[InboxLine] = []
    for item in items:
        age = _age(now, _activity(item, pulls))
        if item.owner is None or (age is not None and age <= limit):
            continue
        subject = texts.inbox_subjects["claim"].format(title=item.title, owner=item.owner.lower())
        clear = texts.inbox_clears["claim"].format(number=item.number, repo=repo)
        lines.append(InboxLine(InboxKind.CLAIM, item.number, age, subject, clear, item=item.number))
    return lines


def stalled_lines(stalled: Iterable[StalledItem], repo: str) -> list[InboxLine]:
    """One line for each stalled item that the metric counts: its phase, its age and the filter
    that selects it, which is why it is not parked (#10590)."""
    texts = MESSAGES.roadmap
    reasons = {
        ("stage",): texts.inbox_subjects["stalled_stage"],
        ("implement",): texts.inbox_subjects["stalled_implement"],
        ("stage", "implement"): texts.inbox_subjects["stalled_both"],
        (): texts.inbox_subjects["stalled_no_filter"],
    }
    return [
        InboxLine(
            InboxKind.STALLED,
            entry.item.number,
            timedelta(seconds=entry.age_seconds),
            texts.inbox_subjects["stalled"].format(
                title=entry.item.title, phase=entry.phase, reason=reasons[entry.selected_by]
            ),
            texts.inbox_clears["stalled"].format(number=entry.item.number, repo=repo),
            item=entry.item.number,
        )
        for entry in stalled
    ]


def _label_names(names: Sequence[str]) -> str:
    shown = ", ".join(names[:CONST_ROADMAP_INBOX_LABEL_NAMES])
    more = len(names) - CONST_ROADMAP_INBOX_LABEL_NAMES
    if more <= 0:
        return shown
    return MESSAGES.roadmap.inbox_subjects["more_labels"].format(names=shown, more=more)


def _label_lines(
    store: RoadmapStore,
    repo: str,
    now: datetime,
    *,
    clone: Path | None = None,
    counted_only: bool = False,
) -> list[InboxLine]:
    """One line for the labels of `.github/labels.yml` that the repository lacks or holds with
    another color or description. Its age is the time since the file last changed, which is a
    lower bound on how long the repository has been behind; the commit is read only then, and not
    for a count. The file comes from the default branch of `clone` when that holds it, else from
    GitHub (#11680)."""
    texts = MESSAGES.roadmap
    existing = [label.model_dump() for label in store.repository_labels()]
    held = (
        read_file_at_revision(clone, "refs/remotes/origin/HEAD", CONST_ROADMAP_LABELS_PATH)
        if clone is not None
        else None
    )
    to_create, to_update, _ = diff_labels(declared_specs(store, ref=None, text=held), existing)
    names = [spec.name for spec in (*to_create, *to_update)]
    if not names:
        return []
    subject = texts.inbox_subjects["labels"].format(
        count=len(names), path=CONST_ROADMAP_LABELS_PATH, names=_label_names(names)
    )
    age = None if counted_only else _age(now, store.path_changed_at(CONST_ROADMAP_LABELS_PATH))
    clear = texts.inbox_clears["labels"].format(repo=repo)
    return [InboxLine(InboxKind.LABELS, None, age, subject, clear)]


def _queue_lines(items: Iterable[Item], repo: str, planned_limit: int) -> list[InboxLine]:
    """One line when the count of Planned items is at the limit of the stage job (#3487). It has
    no number and no age: it is a state of the queue, and a delivery clears it."""
    count = planned_count(items)
    if count < planned_limit:
        return []
    texts = MESSAGES.roadmap
    subject = texts.inbox_subjects["queue"].format(
        count=count, limit=planned_limit, priorities=planned_limit_priorities()
    )
    clear = texts.inbox_clears["queue"].format(repo=repo)
    return [InboxLine(InboxKind.QUEUE, None, None, subject, clear)]


def _stale_change_lines(store: RoadmapStore, items: Iterable[Item], repo: str) -> list[InboxLine]:
    """One line for each active change folder of the default branch whose issue is not an open
    item (#8471). It has no age, because the inbox reads no closed issue: the line names the read
    of the issue and the steps that clear it, because an open issue that has no priority, or that a
    skipped bot filed, is not an open item either and keeps its folder. A repository with no
    `openspec/changes/` gives no line, and any other failed read raises."""
    try:
        paths = store.repository_directories(CONST_OPENSPEC_CHANGES_DIR)
    except GitHubFileNotFoundError:
        return []
    texts = MESSAGES.roadmap
    open_numbers = {item.number for item in items}
    lines: list[InboxLine] = []
    for number, folder in sorted(active_folders(paths).items()):
        if number in open_numbers:
            continue
        subject = texts.inbox_subjects["stale_change"].format(folder=folder, issue=number)
        clear = texts.inbox_clears["stale_change"].format(issue=number, repo=repo, folder=folder)
        lines.append(InboxLine(InboxKind.STALE_CHANGE, number, None, subject, clear, item=number))
    return lines


def _marked(line: InboxLine, wait_days: int) -> InboxLine:
    """The line with its mark when its wait is over `wait_days` (#3494). A line with no age is
    never marked."""
    if line.age is None or line.age <= timedelta(days=wait_days):
        return line
    return replace(line, old_days=wait_days)


def _order(line: InboxLine) -> tuple[int, bool, float]:
    """Kind order, then the oldest first, a line with no age last."""
    seconds = line.age.total_seconds() if line.age is not None else 0.0
    return (list(InboxKind).index(line.kind), line.age is None, -seconds)


_ARCHIVE_FOLDER_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})-(?P<issue>\d+)-"
)
_PENDING_AGENT_BULLET_RE: Final[re.Pattern[str]] = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\[[ xX]\]\s+)?Pending\s+an\s+agent\s*:\s*(?P<text>.+)$",
    re.IGNORECASE,
)
_BACKTICK_SPAN_RE: Final[re.Pattern[str]] = re.compile(r"`([^`]+)`")


def _due_plan_agent_entries(archive_dir: Path, today: date) -> list[tuple[date, int, str]]:
    """Archived plans in `archive_dir` within `CONST_ROADMAP_AGENT_RETENTION_DAYS` holding a
    `Pending an agent:` bullet (#8455)."""
    entries: list[tuple[date, int, str]] = []
    for folder in sorted(archive_dir.iterdir()):
        if not folder.is_dir():
            continue
        matched = _ARCHIVE_FOLDER_RE.match(folder.name)
        if matched is None:
            continue
        try:
            archived_date = date.fromisoformat(matched.group("date"))
        except ValueError:
            continue
        age_days = (today - archived_date).days
        if age_days < 0 or age_days > CONST_ROADMAP_AGENT_RETENTION_DAYS:
            continue
        tasks_path = folder / "tasks.md"
        if not tasks_path.is_file():
            continue
        issue = int(matched.group("issue"))
        for line in tasks_path.read_text(encoding="utf-8").splitlines():
            bullet = _PENDING_AGENT_BULLET_RE.match(line)
            if bullet is not None:
                entries.append((archived_date, issue, bullet.group("text").strip()))
    return entries


def _agent_command_of_bullet(text: str) -> str:
    if span := _BACKTICK_SPAN_RE.search(text):
        return span.group(1).strip()
    return " ".join(text.split())


def _has_agent_result_comment(store: RoadmapStore, issue: int, cache: dict[int, bool]) -> bool:
    if issue not in cache:
        try:
            comments = store.comments_on(issue)
        except GitHubNotAnIssueError:
            cache[issue] = False
        else:
            cache[issue] = any(CONST_ROADMAP_AGENT_RESULT_MARKER in c.body for c in comments)
    return cache[issue]


def _agent_lines(
    store: RoadmapStore,
    items: Iterable[Item],
    repo: str,
    now: datetime,
    *,
    archive_dir: Path | None = None,
) -> list[InboxLine]:
    """Lines for open agent items that hold a list of commands and due post-release bullets in
    `archive_dir` (#8455, #8935).

    The due bullets send one search of the repository's comments for the text of the result marker
    (`CONST_ROADMAP_AGENT_RESULT_SEARCH`), and an archive with no due bullet sends none (#12369).
    The search is a text match, so it also returns an issue whose comment names the marker in a
    sentence: the comments of a returned issue are read, and the line of its plan goes only when a
    comment holds the whole `CONST_ROADMAP_AGENT_RESULT_MARKER`. An issue that the search did not
    return keeps its line with no comment read."""
    texts = MESSAGES.roadmap
    lines: list[InboxLine] = []
    if archive_dir is not None and archive_dir.is_dir():
        entries = _due_plan_agent_entries(archive_dir, now.date())
        candidates: frozenset[int] = frozenset()
        if entries:
            candidates = store.issues_with_comment_phrase(CONST_ROADMAP_AGENT_RESULT_SEARCH)
        seen_results: dict[int, bool] = {}
        for archived_date, issue, text in entries:
            if issue in candidates and _has_agent_result_comment(store, issue, seen_results):
                continue
            latest_start = (
                archived_date + timedelta(days=CONST_ROADMAP_AGENT_RETENTION_DAYS)
            ).isoformat()
            command = f"`{_agent_command_of_bullet(text)}`"
            archived_at = datetime.combine(archived_date, datetime.min.time(), tzinfo=UTC)
            subject = texts.inbox_subjects["agent"].format(
                title=f"#{issue} {text}", command=command, latest_start=latest_start
            )
            clear = texts.inbox_clears["agent"].format(
                command=command,
                number=issue,
                repo=repo,
                marker=CONST_ROADMAP_AGENT_RESULT_MARKER,
            )
            lines.append(
                InboxLine(
                    InboxKind.AGENT,
                    issue,
                    _age(now, archived_at),
                    subject,
                    clear,
                    item=issue,
                )
            )
    for item in items:
        record = item.job_record
        if (
            item.state is not GitHubState.OPEN
            or record.get(RefineRecordKey.NEXT_STEP) != NextStep.AGENT.value
        ):
            continue
        commands = agent_commands(record)
        command = texts.inbox_agent_command_join.join(f"`{cmd}`" for cmd in commands)
        latest_start = record.get(RefineRecordKey.AGENT_LATEST_START) or (
            (now.date() + timedelta(days=CONST_ROADMAP_AGENT_RETENTION_DAYS)).isoformat()
        )
        subject = texts.inbox_subjects["agent"].format(
            title=item.title, command=command, latest_start=latest_start
        )
        clear = texts.inbox_clears["agent"].format(
            command=command,
            number=item.number,
            repo=repo,
            marker=CONST_ROADMAP_AGENT_RESULT_MARKER,
        )
        lines.append(
            InboxLine(
                InboxKind.AGENT,
                item.number,
                _age(now, item.updated_at),
                subject,
                clear,
                item=item.number,
            )
        )
    return lines


def read_inbox(
    store: RoadmapStore,
    *,
    repo: str,
    now: datetime,
    planned_limit: int,
    draft_days: int,
    wait_days: int,
    cluster_lines: Sequence[InboxLine] = (),
    archive_dir: Path | None = None,
    clone: Path | None = None,
    counted_only: bool = False,
) -> Inbox:
    """What waits for a person in `repo` at `now`. It reads the open items, the open pull
    requests, the labels and the labels file, the folders under `openspec/changes/` of the
    default branch, and the newest commit of that file when the labels differ, and writes
    nothing. A line states when the count of Planned items is at `planned_limit`, the limit of the
    stage job, and a line states when an active change folder belongs to an issue that is not an
    open item. A read that fails raises its error, and the labels file of a repository that has
    none fails the read. `cluster_lines` are lines that the caller read from the cluster, such as
    the digest lines of #4832: this function reads GitHub only, so it takes them as they are and
    orders them with the others.

    With `counted_only` the inbox holds only the lines of `COUNTED_KINDS`, and the call sends no
    read that only another kind needs: the check runs of the drafts, the change folders and the
    newest commit of the labels file. With `clone`, an updated clone of `repo`, the labels file
    comes from its default branch (#11680)."""
    items = store.open_items()
    pulls = store.open_pulls()
    named = _named_pulls(items)
    failing = frozenset[int]() if counted_only else _failing_drafts(store, pulls, named)
    lines = [
        *_pull_lines(pulls, named, failing, repo, now, draft_days),
        *_blocked_lines(items, repo, now),
        *_refine_lines(items, repo, now),
        *_split_lines(items, now),
        *_alternatives_lines(items, now),
        *_task_lines(items, repo, now),
        *_failed_lines(items, repo, now),
        *_stage_retry_lines(items, repo, now),
        *_duplicate_flag_lines(items, repo, now),
        *_owner_lines(items, repo, now),
        *_claim_lines(items, pulls, repo, now),
        *_label_lines(store, repo, now, clone=clone, counted_only=counted_only),
        *_queue_lines(items, repo, planned_limit),
        *([] if counted_only else _stale_change_lines(store, items, repo)),
        *cluster_lines,
        *_agent_lines(store, items, repo, now, archive_dir=archive_dir),
    ]
    if counted_only:
        lines = [line for line in lines if line.kind in COUNTED_KINDS]
    ordered = sorted((_marked(line, wait_days) for line in lines), key=_order)
    return Inbox(
        jobs=tuple(line for line in ordered if line.kind not in _PEOPLE_KINDS),
        people=tuple(line for line in ordered if line.kind in _PEOPLE_KINDS),
    )


def _render_line(line: InboxLine) -> str:
    texts = MESSAGES.roadmap
    number = texts.inbox_no_number if line.number is None else f"#{line.number}"
    age = texts.inbox_no_age if line.age is None else format_duration(line.age.total_seconds())
    subject = line.subject
    if line.old_days is not None:
        subject = f"{subject} {texts.inbox_old.format(days=line.old_days)}"
    head = texts.inbox_line.format(number=number, age=age, subject=subject)
    parts = [head, texts.inbox_clear.format(clear=line.clear)]
    if line.item is not None:
        parts.append(texts.inbox_follow.format(command=follow_command(line.item)))
    return "\n".join(parts)


def _render_section(kind: InboxKind, lines: Sequence[InboxLine]) -> str:
    heading = MESSAGES.roadmap.inbox_headings[kind.value].format(
        days=CONST_ROADMAP_INBOX_CLAIM_DAYS
    )
    return "\n".join([heading, *(_render_line(line) for line in lines)])


def _counts(lines: Sequence[InboxLine]) -> str:
    """The count of the lines of each class that has one, in the order of the classes (#3494)."""
    texts = MESSAGES.roadmap
    parts = [
        texts.inbox_count.format(kind=kind.value, count=count)
        for kind in InboxKind
        if (count := sum(1 for line in lines if line.kind is kind))
    ]
    return texts.inbox_counts.format(counts=", ".join(parts))


def render_inbox(inbox: Inbox, *, repo: str, kinds: frozenset[InboxKind] | None = None) -> str:
    """The inbox as the report of the command: the title, the count of the lines of each class,
    and a section for each kind that has a line, the jobs' sections first, then the people's.
    `kinds` keeps the lines of those classes only, and the
    counts stay complete (#3494)."""
    texts = MESSAGES.roadmap
    every = (*inbox.jobs, *inbox.people)
    if not every:
        return texts.inbox_empty.format(repo=repo)
    lines = [line for line in every if kinds is None or line.kind in kinds]
    sections = [
        _render_section(kind, [line for line in lines if line.kind is kind])
        for kind in InboxKind
        if any(line.kind is kind for line in lines)
    ]
    return "\n\n".join([texts.inbox_title.format(repo=repo), _counts(every), *sections])


def emit_inbox_counts(inbox: Inbox, *, repo: str) -> None:
    """Send the count of the lines of each counted kind of `inbox` into OTLP (#2968).

    One gauge value for each kind of `COUNTED_KINDS`, so a kind with no line sends 0: the panel
    shows every counted kind of the repository, also one that a round clears. The label `repo` is
    the key of `RepoRef`, so two spellings of one repository add one series.
    """
    key = RepoRef(repo).key
    lines = (*inbox.jobs, *inbox.people)
    for kind in COUNTED_KINDS:
        count = sum(1 for line in lines if line.kind is kind)
        emit(ROADMAP_INBOX_ITEMS, float(count), {"repo": key, "kind": kind.value})


__all__ = [
    "Inbox",
    "InboxKind",
    "InboxLine",
    "emit_inbox_counts",
    "read_inbox",
    "render_inbox",
    "stalled_lines",
]
