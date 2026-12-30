"""The due check of an alert investigation: which alert issue the next task run takes (#12183).

The incident step opens one issue for each alert. Most of these issues need a cause and not a code
change, so the task job investigates each one before refine plans it. An issue is due when the run
has no result for its current episode. The run records the episode in the job record of the issue.

A run reads metrics and logs, and its comment quotes them. So it starts only when GitHub says that
the repository of the issue is private. An answer that is public, or no answer, starts no run.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_ALERT_WAIT_HOURS,
    CONST_ROADMAP_STATUS_NEW,
)
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.roadmap.claim import claim_labels
from devops_cli.roadmap.incident import INCIDENT_BODY_HEADING, INCIDENT_SEARCH_MARKER
from devops_cli.roadmap.phase import has_person_cause
from devops_cli.roadmap.stores.comment_registry import CommentJob, parse_key_line
from devops_cli.roadmap.stores.store import GitHubState, Item, TaskRecordKey
from devops_cli.roadmap.trust import is_trusted, trusted_replies

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import IssueComment, RoadmapStore

FIRST_EPISODE: Final[str] = "first"
"""The episode of an alert issue whose alert did not start again since the issue opened."""
_KEY_PREFIX: Final[str] = "alert-"
_DAY: Final[timedelta] = timedelta(hours=24)
# The start time in an event comment of the incident step (`IncidentSignal.episode_text`).
_STARTED: Final[re.Pattern[str]] = re.compile(r"\bstarted at (\S+?)\.(?=\s|$)")


def alert_comment_key(number: int) -> str:
    """The key of the investigation comment on issue `number`. The comment is one of the task job."""
    return f"{_KEY_PREFIX}{number}"


def is_alert_issue(item: Item) -> bool:
    """Whether `item` is an open issue that the incident step wrote, by an author that the jobs
    trust. An issue that only quotes the marker of that step is none."""
    return (
        item.state is GitHubState.OPEN
        and not item.is_task
        and not item.is_tracker
        and is_trusted(item)
        and item.body.lstrip().startswith(INCIDENT_BODY_HEADING)
        and INCIDENT_SEARCH_MARKER in item.body
    )


def _is_free(item: Item) -> bool:
    """Whether a run may take `item`: a New alert issue that nobody claims and nobody stopped."""
    return (
        is_alert_issue(item)
        and item.status == CONST_ROADMAP_STATUS_NEW
        and item.owner is None
        and not claim_labels(item.labels)
        and not has_person_cause(item)
    )


def _time(text: str) -> datetime | None:
    """The time that `text` names, in UTC when it has no offset, or None."""
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def alert_episode(item: Item, comments: Sequence[IssueComment]) -> str:
    """The current episode of the alert of `item`: the start time in the newest event comment of the
    incident step when the alert started again after the issue opened, else `FIRST_EPISODE`. The
    step also comments the start of the episode that opened the issue."""
    for comment in reversed(trusted_replies(comments)):
        key = parse_key_line(comment.body)
        if key is None or key.job is not CommentJob.INCIDENT:
            continue
        named = _STARTED.search(comment.body)
        started = _time(named[1]) if named else None
        if named is None or started is None:
            continue
        opened = item.created_at
        return named[1] if opened is not None and started > opened else FIRST_EPISODE
    return FIRST_EPISODE


def current_episode(store: RoadmapStore, item: Item) -> str:
    """`alert_episode` of `item`, with its comments read from `store`."""
    return alert_episode(item, store.comments_on(item.number) if item.comments else ())


def is_private(store: RoadmapStore) -> bool:
    """Whether GitHub says that the repository of `store` is private. A failed read counts as not
    private, so no live data goes to a repository that everybody may read."""
    try:
        return store.repository_is_private()
    except DevOpsCLIError:
        return False


def recent_runs(record: str | None, now: datetime) -> list[str]:
    """The run times of `TaskRecordKey.ALERT_RUNS` in the 24 hours before `now`, the oldest first."""
    times = ((text, _time(text)) for text in (record or "").split())
    return [text for text, moment in times if moment is not None and now - moment < _DAY]


def runs_of_the_day(store: RoadmapStore, now: datetime) -> int:
    """The investigations of the last 24 hours, on open and on closed issues."""
    return sum(
        len(recent_runs(issue.job_record.get(TaskRecordKey.ALERT_RUNS), now))
        for issue in store.issues()
    )


def _needs_run(store: RoadmapStore, item: Item) -> bool:
    """Whether the current episode of `item` has no result. An issue with no recorded run needs no
    read of its comments."""
    done = item.job_record.get(TaskRecordKey.ALERT_EPISODE)
    return not done or done != current_episode(store, item)


def due_alerts(
    store: RoadmapStore,
    *,
    max_runs_per_day: int,
    items: Iterable[Item] | None = None,
    now: datetime | None = None,
) -> list[Item]:
    """The alert issues that a run may take now, the lowest number first. None when the repository
    is not private, or when the runs of the day are used up."""
    free = [item for item in (store.open_items() if items is None else items) if _is_free(item)]
    due = [item for item in free if _needs_run(store, item)]
    if not due or not is_private(store):
        return []
    if runs_of_the_day(store, now or datetime.now(UTC)) >= max_runs_per_day:
        return []
    return sorted(due, key=lambda item: item.number)


def waits_for_investigation(store: RoadmapStore, item: Item, now: datetime | None = None) -> bool:
    """Whether refine leaves `item` until its first investigation ends. The wait ends after
    `CONST_ROADMAP_ALERT_WAIT_HOURS`, so a run that fails holds no issue for longer. Only the mode
    `on` writes a result that refine can read, so no other mode holds an issue."""
    from devops_cli.config.settings import load_settings

    if load_settings().roadmap.task.alerts.mode != "on" or not _is_free(item):
        return False
    if item.job_record.get(TaskRecordKey.ALERT_EPISODE) or item.created_at is None:
        return False
    age = (now or datetime.now(UTC)) - item.created_at
    return age < timedelta(hours=CONST_ROADMAP_ALERT_WAIT_HOURS) and is_private(store)


def investigation_of(comments: Sequence[IssueComment]) -> str | None:
    """The text of the newest investigation among `comments` of trusted authors, or None."""
    for comment in reversed(comments):
        key = parse_key_line(comment.body)
        if key is not None and key.job is CommentJob.TASK and key.key.startswith(_KEY_PREFIX):
            return comment.body
    return None


__all__ = [
    "FIRST_EPISODE",
    "alert_comment_key",
    "alert_episode",
    "current_episode",
    "due_alerts",
    "investigation_of",
    "is_alert_issue",
    "is_private",
    "recent_runs",
    "runs_of_the_day",
    "waits_for_investigation",
]
