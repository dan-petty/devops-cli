"""The Renovate repair round of the row `watch`: one issue for an update that stays red.

A Renovate pull request whose checks fail has no owner. The fix units of the row take the pull
requests of the Service only, and nobody pushes to a `renovate/*` branch, because Renovate replaces
its commits and GitHub merges the branch with no review (docs/SDLC.md). Most of these failures end
with no help: the failed jobs run again, or Renovate rebases the branch. So the round files an issue
only for an update that is still red after `roadmap.renovate_repair.wait_hours`. The issue is a
normal candidate: intake places it, refine and its review judge it, and the implement job delivers
the fix from its own branch. The round calls no model and changes no pull request.

The hidden marker of the issue names the pull request and its branch, so an update gets one issue.
The round closes the issue when the pull request is no longer open and no job or person works on
the issue.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from devops_cli.config.constants import (
    CONST_RENOVATE_GITHUB_APP_SLUG,
    CONST_ROADMAP_RENOVATE_REPAIR_MARKER,
    CONST_ROADMAP_RENOVATE_REPAIR_SETTLE_MINUTES,
    CONST_ROADMAP_SOURCE_AGENT_LABEL,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.config.settings import RoadmapRenovateRepairConfig, load_settings
from devops_cli.exceptions import (
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnauthenticatedError,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.pull_form import SUMMARY_MAX_CHARS, summary_length
from devops_cli.roadmap.steps.fix_checks import has_owner_label
from devops_cli.roadmap.steps.watch import is_app_bot_author
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    ImplementRecordKey,
    IssueRecord,
    RoadmapStore,
    StageRecordKey,
)

logger = logging.getLogger(__name__)

_MARKER_RE: Final[re.Pattern[str]] = re.compile(
    rf"<!-- {re.escape(CONST_ROADMAP_RENOVATE_REPAIR_MARKER)} pull=(\d+) branch=(\S+) -->"
)
_TITLE_PREFIX_RE: Final[re.Pattern[str]] = re.compile(
    r"^\w+(?:\([^)]*\))?!?:\s*(?:update\s+)?", re.I
)
_VERSION_RE: Final[re.Pattern[str]] = re.compile(r"\s+to\s+\S+$")
# The GraphQL API gives the login of a bot with no `[bot]`, and the REST API gives it with one.
_RENOVATE_LOGINS: Final = frozenset(
    {CONST_RENOVATE_GITHUB_APP_SLUG, f"{CONST_RENOVATE_GITHUB_APP_SLUG}[bot]"}
)
_WAITING_STATUSES: Final = frozenset({None, CONST_ROADMAP_STATUS_NEW, CONST_ROADMAP_STATUS_READY})


@dataclass(frozen=True)
class OpenPullChecks:
    """An open pull request with the checks of its newest commit. `failed_at` is the end of the
    last failed check, or None when GitHub gives no time for it."""

    number: int
    title: str
    author: str
    head_ref: str
    body: str = ""
    labels: tuple[str, ...] = ()
    created_at: datetime | None = None
    failed: tuple[str, ...] = ()
    failed_at: datetime | None = None
    pending: bool = False

    @property
    def is_renovate(self) -> bool:
        """Whether the Renovate App opened the pull request."""
        return self.author in _RENOVATE_LOGINS


@dataclass(frozen=True)
class RenovateRepairRound:
    """What one round did: the pull requests that are due, the issues that it filed and the issues
    that it closed. In mode `plan`, `filed` and `closed` are empty."""

    due: tuple[int, ...] = ()
    filed: tuple[int, ...] = ()
    closed: tuple[int, ...] = ()


def repair_marker(pull: OpenPullChecks) -> str:
    """The hidden line of the issue that repairs `pull`."""
    return (
        f"<!-- {CONST_ROADMAP_RENOVATE_REPAIR_MARKER} pull={pull.number} branch={pull.head_ref} -->"
    )


def _one_line(text: str) -> str:
    """`text` on one line and with no backtick, so that it stays one code span."""
    return " ".join(text.replace("`", "").split())


def repair_title(pull: OpenPullChecks) -> str:
    """The title of the issue: type `fix`, so that the plan and implement jobs take it, and a
    summary of at most `SUMMARY_MAX_CHARS`. The version leaves first when the summary is too long."""
    subject = _TITLE_PREFIX_RE.sub("", _one_line(pull.title))
    lead = "repair the update of "
    if summary_length(lead + subject) > SUMMARY_MAX_CHARS:
        subject = _VERSION_RE.sub("", subject)
    while summary_length(lead + subject) > SUMMARY_MAX_CHARS and " " in subject:
        subject = subject.rsplit(" ", 1)[0]
    return f"fix(deps): {(lead + subject)[:SUMMARY_MAX_CHARS]}"


def repair_body(pull: OpenPullChecks, *, repo: str, now: datetime) -> str:
    """The body of the issue. It names the failed checks and holds no log text."""
    opened = pull.created_at or now
    return MESSAGES.roadmap.renovate_repair_body.format(
        number=pull.number,
        title=_one_line(pull.title),
        hours=int((now - opened).total_seconds() // 3600),
        checks="\n".join(f"- `{_one_line(name)}`" for name in pull.failed),
        url=f"https://github.com/{repo}/pull/{pull.number}/checks",
        branch=pull.head_ref,
        marker=repair_marker(pull),
    )


def _names_pull(text: str, number: int, repo: str) -> bool:
    """Whether `text` names pull request `number` of `repo`: `#n` with no other repository before
    it, or its address."""
    pattern = rf"(?<![\w/#-])#{number}\b|{re.escape(repo)}(?:#|/pull/){number}\b"
    return re.search(pattern, text) is not None


def _is_red(pull: OpenPullChecks, config: RoadmapRenovateRepairConfig, now: datetime) -> bool:
    """Whether the update is old enough and its newest commit is red with no check that runs. The
    failure is also older than the settle time, in which the failed jobs run again."""
    if not pull.failed or pull.pending or pull.created_at is None:
        return False
    if now - pull.created_at < timedelta(hours=config.wait_hours):
        return False
    settle = timedelta(minutes=CONST_ROADMAP_RENOVATE_REPAIR_SETTLE_MINUTES)
    return pull.failed_at is None or now - pull.failed_at >= settle


def due_repairs(
    issues: Sequence[IssueRecord],
    pulls: Sequence[OpenPullChecks],
    *,
    repo: str,
    now: datetime,
    config: RoadmapRenovateRepairConfig,
) -> list[OpenPullChecks]:
    """The Renovate pull requests that get an issue in this round, the oldest first.

    A pull request with an owner label, with an earlier repair issue, or that an open issue or
    another open pull request names is left out: someone works on it. The count stays inside
    `max_per_day` new issues in 24 hours and `max_open` open issues for the repository."""
    repairs = _repair_issues(issues)
    open_repairs = [found for found in repairs if found[0].state is GitHubState.OPEN]
    recent = sum(
        1
        for issue, _, _ in repairs
        if issue.created_at is not None and now - issue.created_at < timedelta(days=1)
    )
    room = min(config.max_per_day - recent, config.max_open - len(open_repairs))
    if room <= 0:
        return []
    filed_pulls = {number for _, number, _ in repairs}
    held_branches = {branch for _, _, branch in open_repairs}
    texts = [
        f"{issue.title}\n{issue.body}"
        for issue in issues
        if issue.state is GitHubState.OPEN and issue.author_login not in _RENOVATE_LOGINS
    ]
    texts += [f"{pull.title}\n{pull.body}" for pull in pulls if not pull.is_renovate]
    due = [
        pull
        for pull in pulls
        if pull.is_renovate
        and _is_red(pull, config, now)
        and not has_owner_label(pull.labels)
        and pull.number not in filed_pulls
        and pull.head_ref not in held_branches
        and not any(_names_pull(text, pull.number, repo) for text in texts)
    ]
    return sorted(due, key=lambda pull: (pull.created_at or now, pull.number))[:room]


def _repair_issues(issues: Sequence[IssueRecord]) -> list[tuple[IssueRecord, int, str]]:
    """Each repair issue of the Service, with the pull request and the branch of its marker. An
    issue of another author does not count: a copied marker holds and closes nothing."""
    found: list[tuple[IssueRecord, int, str]] = []
    for issue in issues:
        match = _MARKER_RE.search(issue.body)
        if match is not None and is_app_bot_author(issue.author_login or ""):
            found.append((issue, int(match.group(1)), match.group(2)))
    return found


def _waits(store: RoadmapStore, issue: IssueRecord) -> bool:
    """Whether no job and no person works on the open repair issue `issue`."""
    if has_owner_label(issue.labels):
        return False
    item = store.item(issue.number)
    if item is None:
        return True
    record = item.job_record
    started = (StageRecordKey.JOB, StageRecordKey.PR, ImplementRecordKey.JOB, ImplementRecordKey.PR)
    return item.status in _WAITING_STATUSES and not any(record.get(key) for key in started)


def run_renovate_repair_round(
    store: RoadmapStore, pulls: Sequence[OpenPullChecks], *, repo: str, now: datetime
) -> RenovateRepairRound:
    """File the due issues of `repo` and close the ones with nothing left to repair. `pulls` holds
    every open pull request of the repository. A failed write ends the round and not the row: the
    next round reads GitHub again."""
    config = load_settings().roadmap.renovate_repair
    if config.mode == "off":
        return RenovateRepairRound()
    issues = store.issues()
    due = due_repairs(issues, pulls, repo=repo, now=now, config=config)
    open_numbers = {pull.number for pull in pulls}
    ended = [
        issue
        for issue, number, _ in _repair_issues(issues)
        if issue.state is GitHubState.OPEN and number not in open_numbers and _waits(store, issue)
    ]
    due_numbers = tuple(pull.number for pull in due)
    if config.mode != "on":
        if due or ended:
            logger.info(
                MESSAGES.roadmap.renovate_repair_plan.format(
                    repo=repo,
                    due=", ".join(f"#{number}" for number in due_numbers) or "none",
                    ended=", ".join(f"#{issue.number}" for issue in ended) or "none",
                )
            )
        return RenovateRepairRound(due=due_numbers)
    filed: list[int] = []
    closed: list[int] = []
    try:
        for issue in ended:
            store.close(
                issue.number,
                CloseReason.COMPLETED,
                comment=MESSAGES.roadmap.renovate_repair_ended,
            )
            closed.append(issue.number)
        for pull in due:
            created = store.create_issue(
                repair_title(pull),
                repair_body(pull, repo=repo, now=now),
                labels=(CONST_ROADMAP_SOURCE_AGENT_LABEL,),
            )
            filed.append(created.number)
            logger.info(
                MESSAGES.roadmap.renovate_repair_filed.format(
                    repo=repo, issue=created.number, pull=pull.number
                )
            )
    except GitHubRateLimitError, GitHubUnauthenticatedError:
        raise
    except GitHubOperationError as error:
        logger.warning("The Renovate repair round of %s stopped: %s", repo, error)
    return RenovateRepairRound(due=due_numbers, filed=tuple(filed), closed=tuple(closed))
