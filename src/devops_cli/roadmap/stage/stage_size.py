"""Measure the size of a staged plan, classify counter series by size and item class (#4815), and
derive the effort that a planned bug item lacks from the size of its plan (#11289)."""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict

from devops_cli.config.constants import CONST_ROADMAP_STATUS_PLANNED, CONST_ROADMAP_STATUS_READY
from devops_cli.roadmap.commit_title import commit_type
from devops_cli.roadmap.plan_read import PlanReadError, group_files
from devops_cli.roadmap.stage.stage_specs import read_spec
from devops_cli.roadmap.step_files import parse_task_groups
from devops_cli.roadmap.stores.store import GitHubState, Item, StageRecordKey, recorded_plan

logger = logging.getLogger(__name__)

_TASKS_PATH: Final[re.Pattern[str]] = re.compile(r"^(?:.+/)?tasks\.md$")
_SPEC_PATH: Final[re.Pattern[str]] = re.compile(r"^(?:.+/)?specs/.+/spec\.md$")
_BUG_LABEL: Final[str] = "type/bug"
_EFFORT_STATUSES: Final[frozenset[str]] = frozenset(
    {CONST_ROADMAP_STATUS_READY, CONST_ROADMAP_STATUS_PLANNED}
)


class SizeBucket(StrEnum):
    """Bounded size bucket values emitted on stage and implement counters."""

    NONE = "none"
    S = "s"
    M = "m"
    L = "l"
    XL = "xl"


SIZE_BUCKETS: Final[tuple[str, ...]] = tuple(bucket.value for bucket in SizeBucket)


def size_bucket_of(groups: int) -> SizeBucket:
    """Return the bounded `size_bucket` for `groups` numbered plan groups."""
    if groups <= 0:
        return SizeBucket.NONE
    if groups == 1:
        return SizeBucket.S
    if groups == 2:
        return SizeBucket.M
    if groups <= 4:
        return SizeBucket.L
    return SizeBucket.XL


def effort_of(tasks: int) -> str:
    """Return the Effort of a plan with `tasks` tasks (#11289). A plan with more than 20 tasks is
    `High`, because one implement Job does not finish it."""
    if tasks <= 5:
        return "Low"
    return "Medium" if tasks <= 20 else "High"


def item_class_of(title: str) -> str:
    """Return the bounded `item_class` for `title` (one of `CONST_BRANCH_TYPES`, default `chore`)."""
    return commit_type(title) or "chore"


class StageSize(BaseModel):
    """Summary counts stored in `stage.size` when a plan is staged."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    groups: int = 0
    tasks: int = 0
    requirements: int = 0
    paths: int = 0

    @property
    def record(self) -> str:
        """Serialize as JSON for the `stage.size` job record key."""
        return self.model_dump_json()

    @property
    def bucket(self) -> SizeBucket:
        """Return the bounded size bucket corresponding to `groups`."""
        return size_bucket_of(self.groups)


def _group_paths(group_text: str) -> tuple[str, ...]:
    try:
        parsed = group_files(group_text)
    except PlanReadError:
        return ()
    return (*parsed.reads, *parsed.changes)


def plan_size(files: Mapping[str, str]) -> StageSize:
    """Count numbered groups, tasks, requirements, and distinct planned paths from staged `files`."""
    task_groups = [
        group
        for path, text in sorted(files.items())
        if _TASKS_PATH.match(path)
        for group in parse_task_groups(text)
    ]
    requirements = sum(
        len(read_spec(text).requirements)
        for path, text in sorted(files.items())
        if _SPEC_PATH.match(path)
    )
    distinct_paths = {path for group in task_groups for path in _group_paths(group.text)}
    return StageSize(
        groups=len(task_groups),
        tasks=sum(len(group.tasks) for group in task_groups),
        requirements=requirements,
        paths=len(distinct_paths),
    )


def recorded_size(item: Item) -> StageSize | None:
    """Return the parsed `stage.size` record of `item`, or None if missing or malformed."""
    raw = item.job_record.get(StageRecordKey.SIZE)
    if not raw:
        return None
    try:
        return StageSize.model_validate_json(raw)
    except ValueError:
        logger.warning("The stage.size recorded on #%d is not a valid StageSize.", item.number)
        return None


def missing_effort(item: Item) -> str | None:
    """Return the effort that the size of its plan gives to `item`, or None when it gets none
    (#11289). An open bug item with no effort gets one when it is Ready or Planned and its record
    names its plan pull request. A plan that the Service did not measure gives no effort, and the
    size that stays after a person rejected the plan gives none."""
    if item.state is not GitHubState.OPEN or item.effort or _BUG_LABEL not in item.labels:
        return None
    if item.status not in _EFFORT_STATUSES or recorded_plan(item) is None:
        return None
    size = recorded_size(item)
    return effort_of(size.tasks) if size is not None and size.tasks > 0 else None


def recorded_bucket(item: Item) -> SizeBucket:
    """Return the `SizeBucket` of `item`'s recorded `stage.size`, or `SizeBucket.NONE`."""
    size = recorded_size(item)
    return size.bucket if size is not None else SizeBucket.NONE


__all__ = [
    "SIZE_BUCKETS",
    "SizeBucket",
    "StageSize",
    "effort_of",
    "item_class_of",
    "missing_effort",
    "plan_size",
    "recorded_bucket",
    "recorded_size",
    "size_bucket_of",
]
