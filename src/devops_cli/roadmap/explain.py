"""`devops roadmap explain`: why the refine job, the stage job and the implement job take an item
or leave it out (#2911, #3483).

The command holds no rule of its own. The issue is judged by the selection of each job, through
the same functions the jobs call (`refine_left_out`, `read_stage_selection` and `plan_implement`).
The walks of the stage job and the implement job take the issue as `probe`, so that they judge it
also after the limit. Refine has no limit to probe: its reason is the wait of the item. The reason of the first rule that fails
is the text that the "Left out" list of the plan prints. The order is the order of the code: the
issue is an open item, then the filter, then the rules of the job, then the limit of a run.

The command calls no model and writes nothing to git or to GitHub. It reads what the plans read, and
the ADRs of the clone for an item whose alternatives check read them (#11798).
The report gives the state of a stop of the item too: the step, the class and the action that is
left (#3648).
The stage job finds a task group over the budget only after the model plans the item, so the
command reports that rule from the record of an earlier run (`stage.needs_split`), as the job
does. The failures ledger of the Service counts failed rounds for each job, not for each item, and
the Service keeps it on its own volume: the command does not read it. It reads the hold of the
implement lane of the repository (#11389), which `valkey-roadmap` holds, so a process with no
`roadmap.state.url` names no hold.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Final, NamedTuple

from devops_cli.config.constants import CONST_OPENSPEC_CONFIG_PATH, CONST_ROADMAP_ADR_DIRECTORY
from devops_cli.config.defaults import DEFAULT_ROADMAP_IMPLEMENT_LIMIT
from devops_cli.config.settings import load_settings
from devops_cli.git.worktree_add import read_remote_heads, tracked_heads
from devops_cli.github.client import PullStatus
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.output.formatters.scalars import format_duration
from devops_cli.roadmap.adr import adrs_in_force, number_of
from devops_cli.roadmap.alternatives import adr_hash_of, next_try
from devops_cli.roadmap.alternatives_due import checked_at, skip_class_of
from devops_cli.roadmap.dependencies import TrackerEntry, TrackerWork, tracker_work
from devops_cli.roadmap.due import DueSubject, Job, due_jobs
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.follow import follow_command
from devops_cli.roadmap.implement.consecutive_failures import (
    ImplementHold,
    get_consecutive_failures,
)
from devops_cli.roadmap.implement.implement import (
    ImplementPlan,
    effort_filter,
    implement_efforts,
    plan_implement,
)
from devops_cli.roadmap.pause import format_utc_iso
from devops_cli.roadmap.phase import phase as derive_phase
from devops_cli.roadmap.phase import phase_age as derive_phase_age
from devops_cli.roadmap.plan_read import files_at, tree_files
from devops_cli.roadmap.planned import PlannedChanges, read_planned_changes
from devops_cli.roadmap.refine.refine import refine_due_reason, refine_left_out
from devops_cli.roadmap.stage.stage import LeftOut, StageFilter, read_stage_selection
from devops_cli.roadmap.stage.stage_left_out import LeftOutKind
from devops_cli.roadmap.stop_state import StopState, stop_state_of
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    GitHubState,
    ImplementRecordKey,
    ImplementResult,
    Item,
    RoadmapStore,
    is_onboarding_issue,
    no_item_reason,
)

_GIT_OPERATION: Final[str] = "roadmap.explain"


class JobVerdict(NamedTuple):
    """Whether a job takes the item, and, when it does not, the reason of the first rule that
    fails."""

    takes: bool
    reason: str = ""


@dataclass(frozen=True)
class Explanation:
    """The verdict of each job for one issue. `title` is empty only for an issue that does not
    exist or is a pull request: an onboarding issue and an issue of an author in
    `roadmap.skip_authors` are no item and keep their title. `stop` is None for an item whose
    record holds no stop, and `implement_hold` is None when the implement lane is not held.
    `alternatives_retry` says when the alternatives check tries again an item in the delay of a failed
    check, and is empty for each other item (#11686). `stage_filter` and `implement_filter` are the
    entries of the two filters, and `filters_from_option` says that the `--filter` option gave them
    rather than the settings of the process (#11960)."""

    repo: str
    number: int
    title: str
    refine: JobVerdict
    stage: JobVerdict
    implement: JobVerdict
    implement_effort: str = ""
    phase: str = ""
    phase_age: float = 0.0
    due_jobs: tuple[str, ...] = ()
    alternatives_retry: str = ""
    stage_filter: tuple[str, ...] = ()
    implement_filter: tuple[str, ...] = ()
    filters_from_option: bool = False
    stop: StopState | None = None
    is_tracker: bool = False
    tracker_sub_issues: tuple[TrackerEntry, ...] = ()
    tracker_related_issues: tuple[TrackerEntry, ...] = ()
    onboarding_issue: int | None = None
    implement_hold: ImplementHold | None = None


def _verdict(
    number: int, left_out: Iterable[LeftOut], beyond: Collection[int], limit: int
) -> JobVerdict:
    """The verdict that a walk gives for the probe: its reason when a rule left it out, the limit
    when it passes every rule behind a full run, else yes."""
    for left in left_out:
        if left.number == number:
            return JobVerdict(False, left.reason)
    if number in beyond:
        return JobVerdict(False, MESSAGES.roadmap.item_left_limit.format(limit=limit))
    return JobVerdict(True)


class _Reads(NamedTuple):
    """What both jobs read from git: the heads of `origin` and the plans on the default branch."""

    heads: str
    planned: PlannedChanges


def _refine_verdict(
    store: RoadmapStore, item: Item, tracked_paths: Collection[str] | None = None
) -> JobVerdict:
    """Whether a round of the refine job takes the item, and, when it does not, why: the rule of
    `refine_left_out`, which the round uses (#3483). `tracked_paths` is the set of files of the
    default branch, which keeps a value that is no path out of the references of a wait (#6444)."""
    why = refine_left_out(store, item, tracked_paths=tracked_paths)
    if why is not None:
        return JobVerdict(False, why)
    return JobVerdict(True, refine_due_reason(store, item))


def _stage_verdict(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path,
    item: Item,
    filters: StageFilter,
    limit: int,
    planned_limit: int,
    reads: _Reads,
) -> JobVerdict:
    if (why := filters.mismatch(item)) is not None:
        return JobVerdict(False, why)
    selection = read_stage_selection(
        store,
        repo=repo,
        source=source,
        filters=filters,
        limit=limit,
        planned_limit=planned_limit,
        probe=item.number,
        heads=reads.heads,
        planned=reads.planned,
    ).selection
    return _verdict(item.number, selection.left_out, selection.beyond, limit)


def _implement_effort_line(
    plan: ImplementPlan | None, item: Item, efforts: Sequence[str], filters: StageFilter
) -> str:
    """The line that names the effort set of the implement job and whether the fallback pass
    applies to the item (#3385). The fallback applies when the pass in use takes the effort of the
    item and that pass is a later value of the set. When no pass takes an item, no pass is in use,
    so the fallback does not apply."""
    texts = MESSAGES.roadmap
    if "effort" in filters.families:
        return texts.explain_effort_explicit
    own = next((value for value in efforts if f"effort/{value}" in item.labels), "")
    applies = plan is not None and bool(own) and own != efforts[0] and plan.effort == own
    return texts.explain_effort_line.format(
        efforts=",".join(efforts),
        state=texts.explain_effort_applies if applies else texts.explain_effort_not_applies,
    )


def _implement_verdict(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path,
    item: Item,
    filters: StageFilter,
    limit: int,
    reads: _Reads,
) -> tuple[JobVerdict, str]:
    """The verdict of the implement job for `item`, and the line that names its effort set (#3385).
    The filter of the set names the efforts that the job takes, so an item of another effort gets
    the reason of the filter."""
    efforts = implement_efforts()
    if (why := effort_filter(filters, efforts).mismatch(item)) is not None:
        return JobVerdict(False, why), _implement_effort_line(None, item, efforts, filters)
    plan = plan_implement(
        store,
        repo=repo,
        source=source,
        filters=filters,
        limit=limit,
        probe=item.number,
        remote_heads=reads.heads,
        planned=reads.planned,
    )
    verdict = _verdict(item.number, plan.left_out, plan.beyond, limit)
    if verdict.takes:
        target = next((t for t in plan.selected if t.item.number == item.number), None)
        if target is not None and target.plan_older:
            verdict = JobVerdict(True, MESSAGES.roadmap.implement_explain_plan_older)
    return verdict, _implement_effort_line(plan, item, efforts, filters)


def waits_behind_throttle(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path | str,
    items: Iterable[Item],
    stage_filters: StageFilter,
    implement_filters: StageFilter,
    stage_limit: int | None = None,
    implement_limit: int | None = None,
    planned_limit: int | None = None,
    pulls: Mapping[int, PullStatus] | None = None,
    running_units: Collection[int] = (),
    now: datetime | None = None,
) -> frozenset[int]:
    """The numbers of `items` that wait behind the stage or implement throttle (#10771).

    An item waits behind the throttle when at least one stage or implement job is due for it, each
    such job selects the item by filter, and the selection of the job leaves it out only because
    higher-priority items fill the run limit, or, for stage, because the Planned queue is at
    `roadmap.stage.planned_limit`. The selection is the one that `devops roadmap explain` reports:
    `read_stage_selection` and `plan_implement` judge each due item as a probe. An item that a rule
    leaves out, and an item with no due stage or implement job, is not in the set.

    `source` is a clone that its owner keeps up to date. The check reads the branches of the last
    fetch and runs no fetch: the metrics job reads the clone while a sweep fetches in it, and two
    fetches at one time fail on the lock of a ref (#11129).
    """
    listed = list(items)
    by_number = {item.number: item for item in listed}
    due = {
        item.number: due_jobs(
            DueSubject(item=item, pulls=pulls or {}, running_units=running_units, now=now)
        )
        for item in listed
    }
    stage_due = {
        number
        for number, jobs in due.items()
        if Job.STAGE in jobs and stage_filters.matches(by_number[number])
    }
    implement_due = {
        number
        for number, jobs in due.items()
        if Job.IMPLEMENT in jobs and implement_filters.matches(by_number[number])
    }
    if not stage_due and not implement_due:
        return frozenset()
    checkout = Path(source)
    stage_settings = load_settings().roadmap.stage
    reads = _Reads(
        tracked_heads(checkout),
        read_planned_changes(checkout, operation=_GIT_OPERATION, fetch=False),
    )
    stage_beyond: set[int] = set()
    stage_kinds: dict[int, LeftOutKind] = {}
    if stage_due:
        selection = read_stage_selection(
            store,
            repo=repo,
            source=checkout,
            filters=stage_filters,
            limit=stage_limit or stage_settings.limit,
            planned_limit=planned_limit or stage_settings.planned_limit,
            probes=tuple(stage_due),
            heads=reads.heads,
            planned=reads.planned,
            now=now,
        ).selection
        stage_beyond = set(selection.beyond)
        stage_kinds = {left.number: left.kind for left in selection.left_out}
    implement_beyond: set[int] = set()
    if implement_due:
        plan = plan_implement(
            store,
            repo=repo,
            source=checkout,
            filters=implement_filters,
            limit=implement_limit or DEFAULT_ROADMAP_IMPLEMENT_LIMIT,
            probes=tuple(implement_due),
            remote_heads=reads.heads,
            planned=reads.planned,
            fetch=False,
        )
        implement_beyond = set(plan.beyond)
    found: set[int] = set()
    for number in due:
        throttle: list[bool] = []
        if number in stage_due:
            throttle.append(
                number in stage_beyond or stage_kinds.get(number) is LeftOutKind.QUEUE_FULL
            )
        if number in implement_due:
            throttle.append(number in implement_beyond)
        if throttle and all(throttle):
            found.add(number)
    return frozenset(found)


def explain_item(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path | str,
    number: int,
    stage_filters: StageFilter,
    implement_filters: StageFilter,
    stage_limit: int | None = None,
    implement_limit: int | None = None,
    planned_limit: int | None = None,
    filters_from_option: bool = False,
) -> Explanation:
    """Why each job takes issue `number` or leaves it out, with no model call and no write.
    `source` is the clone of the repository. A limit left as None is the limit that the Service
    uses for the job: `roadmap.stage.limit` for stage, one item for implement. A `planned_limit`
    left as None is `roadmap.stage.planned_limit`. `filters_from_option` says that the `--filter`
    option gave the two filters, and not the settings of this process (#11960)."""
    explanation = partial(
        Explanation,
        repo,
        number,
        stage_filter=stage_filters.entries(),
        implement_filter=implement_filters.entries(),
        filters_from_option=filters_from_option,
    )
    item = store.item(number)
    if item is not None and item.state is not GitHubState.OPEN:
        refusal = JobVerdict(False, MESSAGES.roadmap.item_left_closed)
        return explanation(item.title, refusal, refusal, refusal)
    if item is None:
        issue = store.issue(number)
        refusal = JobVerdict(False, no_item_reason(issue))
        title = issue.title if issue is not None else ""
        return explanation(title, refusal, refusal, refusal)
    checkout = Path(source)
    stage_settings = load_settings().roadmap.stage
    reads = _Reads(
        read_remote_heads(checkout), read_planned_changes(checkout, operation=_GIT_OPERATION)
    )
    # A round of the Service reads the commit of the default branch, which the read of the plans
    # fetched, and not the branch that the clone of a person holds (#6444).
    tracked_paths = frozenset(
        tree_files(checkout, f"origin/{reads.planned.default}", operation=_GIT_OPERATION)
    )
    implement, implement_effort = _implement_verdict(
        store,
        repo=repo,
        source=checkout,
        item=item,
        filters=implement_filters,
        limit=implement_limit or DEFAULT_ROADMAP_IMPLEMENT_LIMIT,
        reads=reads,
    )
    pulls = _delivery_pulls(repo, item)
    item_phase = derive_phase(item, pulls=pulls).value
    item_phase_age = derive_phase_age(item, pulls=pulls)
    moment = datetime.now(UTC)
    alternatives = load_settings().roadmap.alternatives
    subject = DueSubject(
        item=item,
        pulls=pulls or {},
        now=moment,
        alternatives_retry_days=alternatives.retry_days,
        alternatives_recheck_days=alternatives.recheck_days,
        alternatives_adr_hash=_adr_hash(
            item, checkout, f"origin/{reads.planned.default}", tracked_paths
        ),
    )
    item_due = tuple(sorted(job.value for job in due_jobs(subject)))
    work = tracker_work(item, store.open_items()) if item.is_tracker else TrackerWork()
    stage = _stage_verdict(
        store,
        repo=repo,
        source=checkout,
        item=item,
        filters=stage_filters,
        limit=stage_limit or stage_settings.limit,
        planned_limit=planned_limit or stage_settings.planned_limit,
        reads=reads,
    )
    onboarding_issue: int | None = None
    if not stage.takes and CONST_OPENSPEC_CONFIG_PATH in stage.reason:
        onboarding_issue = _find_onboarding_issue(store)
    return explanation(
        item.title,
        _refine_verdict(store, item, tracked_paths),
        stage,
        implement,
        implement_effort=implement_effort,
        phase=item_phase,
        phase_age=item_phase_age,
        due_jobs=item_due,
        alternatives_retry=_alternatives_retry_line(item, alternatives.retry_days, moment),
        stop=stop_state_of(item),
        is_tracker=item.is_tracker,
        tracker_sub_issues=work.sub_issues,
        tracker_related_issues=work.related,
        onboarding_issue=onboarding_issue,
        implement_hold=get_consecutive_failures().hold(repo),
    )


def _adr_hash(item: Item, checkout: Path, rev: str, paths: Collection[str]) -> str | None:
    """The hash of the ADRs in force at commit `rev` of `checkout`, whose files are `paths`, or None
    for an item with no check and for a skip class, whose check reads no ADR. The round reads the
    same texts from GitHub, and the clone needs no request (#11798)."""
    if checked_at(item) is None or skip_class_of(item) is not None:
        return None
    wanted = [
        path
        for path in paths
        if number_of(path) is not None
        and PurePosixPath(path).parent == PurePosixPath(CONST_ROADMAP_ADR_DIRECTORY)
    ]
    texts = files_at(checkout, rev, wanted, operation=_GIT_OPERATION)
    return adr_hash_of(adrs_in_force(texts))


def _alternatives_retry_line(item: Item, retry_days: int, now: datetime) -> str:
    """When the alternatives check tries `item` again, for an item in the delay of a failed check,
    with the class of the failure, or the class of its error when it has no failure class."""
    until = next_try(item, retry_days=retry_days, now=now)
    if until is None:
        return ""
    record = item.job_record
    return MESSAGES.roadmap.explain_alternatives_retry.format(
        cause=record.get(AlternativesRecordKey.FAILED_CLASS)
        or record.get(AlternativesRecordKey.FAILED_ERROR),
        until=until.astimezone(UTC).strftime("%Y-%m-%d %H:%M"),
    )


def _find_onboarding_issue(store: RoadmapStore) -> int | None:
    """Return the first open issue that `is_onboarding_issue` names, if any (#4664). The test is
    the start-of-body test of the roadmap listing, so an issue that quotes the marker after other
    text is no onboarding issue (#8469)."""
    for candidate in store.issues():
        if candidate.state is GitHubState.OPEN and is_onboarding_issue(candidate):
            return candidate.number
    return None


def _delivery_pulls(repo: str, item: Item) -> dict[int, PullStatus] | None:
    """The pull request of a drafted delivery, by its number, for the phase; None for another
    item (#6559). The record cannot say whether the draft is still a draft: the watch row or the
    plan path marks it ready, and the review step makes it a draft again. So the explanation reads
    the pull request of `implement.pr`, one read."""
    record = item.job_record
    pull = record.get(ImplementRecordKey.PR) or ""
    if record.get(ImplementRecordKey.RESULT) != ImplementResult.DRAFTED or not pull.isdecimal():
        return None
    return {int(pull): get_github_session().client.get_pull_status(repo, int(pull))}


def _stop_lines(explained: Explanation) -> list[str]:
    """The lines of the stop of the item (#3648): the step, the class and the action that is
    left. A record with no class and no action left says that it holds none."""
    stop = explained.stop
    if stop is None:
        return []
    texts = MESSAGES.roadmap
    lines = [texts.explain_stop_step.format(step=stop.step)]
    lines.append(
        texts.explain_stop_class.format(failure_class=stop.failure_class)
        if stop.failure_class
        else texts.explain_stop_no_class
    )
    lines.append(
        texts.explain_stop_action.format(action=stop.action_left)
        if stop.action_left
        else texts.explain_stop_no_action
    )
    return lines


def _tracker_lines(explained: Explanation) -> list[str]:
    """Render open sub-issues and open related issues when `explained` is a tracker."""
    if not (
        explained.is_tracker or explained.tracker_sub_issues or explained.tracker_related_issues
    ):
        return []
    texts = MESSAGES.roadmap
    lines: list[str] = []
    if explained.tracker_sub_issues:
        lines.append(texts.explain_tracker_sub_issues_heading.format(number=explained.number))
        for entry in explained.tracker_sub_issues:
            block_state = (
                texts.explain_tracker_blocked_by.format(
                    issues=", ".join(f"#{blocker}" for blocker in entry.blockers)
                )
                if entry.blockers
                else texts.explain_tracker_unblocked
            )
            lines.append(
                texts.explain_tracker_sub_issue_line.format(
                    number=entry.number,
                    status=entry.status or "None",
                    block_state=block_state,
                    title=entry.title,
                )
            )
    else:
        lines.append(texts.explain_tracker_no_sub_issues.format(number=explained.number))
    if explained.tracker_related_issues:
        related = ", ".join(
            texts.explain_tracker_related_item.format(
                number=entry.number, status=entry.status or "None", title=entry.title
            )
            for entry in explained.tracker_related_issues
        )
        lines.append(texts.explain_tracker_related.format(issues=related))
    return lines


def render_explanation(explained: Explanation) -> str:
    """The explanation as the report of the command: the issue, then one line for each job, the line
    of the hold of the implement lane, the lines of the stop of the item, the line of the effort
    set, and the command that follows the run of the item."""
    texts = MESSAGES.roadmap
    title = (
        texts.explain_title.format(
            repo=explained.repo, number=explained.number, title=explained.title
        )
        if explained.title
        else texts.explain_title_untitled.format(repo=explained.repo, number=explained.number)
    )
    lines = [title]
    if explained.phase:
        lines.append(
            texts.explain_phase_line.format(
                phase=explained.phase,
                age=format_duration(explained.phase_age),
            )
        )
    if explained.phase or explained.due_jobs:
        lines.append(
            texts.explain_due_jobs_line.format(
                jobs=", ".join(explained.due_jobs) if explained.due_jobs else "none",
            )
        )
    origin = (
        texts.explain_filter_origin_option
        if explained.filters_from_option
        else texts.explain_filter_origin_process
    )
    lines.append(
        texts.explain_filters_line.format(
            origin=origin,
            stage=", ".join(explained.stage_filter) or "none",
            implement=", ".join(explained.implement_filter) or "none",
        )
    )
    if explained.alternatives_retry:
        lines.append(explained.alternatives_retry)
    lines.append("")
    for job, verdict in (
        (texts.explain_job_refine, explained.refine),
        (texts.explain_job_stage, explained.stage),
        (texts.explain_job_implement, explained.implement),
    ):
        line = (
            (texts.explain_line_yes_reason if verdict.reason else texts.explain_line_yes)
            if verdict.takes
            else texts.explain_line_no
        )
        lines.append(line.format(job=job, reason=verdict.reason))
    if explained.implement_hold is not None:
        lines.append(
            texts.explain_implement_hold.format(
                since=format_utc_iso(explained.implement_hold.since),
                failure_class=FailureClass.JOB_START_FAILED.value,
            )
        )
    if explained.onboarding_issue is not None:
        lines.append(texts.explain_onboarding_issue.format(number=explained.onboarding_issue))
    lines.extend(_stop_lines(explained))
    lines.extend(_tracker_lines(explained))
    if explained.implement_effort:
        lines.append(explained.implement_effort)
    lines.append(texts.explain_follow.format(command=follow_command(explained.number)))
    return "\n".join(lines)


__all__ = [
    "Explanation",
    "JobVerdict",
    "explain_item",
    "render_explanation",
    "waits_behind_throttle",
]
