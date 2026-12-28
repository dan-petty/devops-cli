"""When the check of an item by the alternatives job is due (#2650, #2946, #4661, #11798).

`check_is_due` is the one rule. The round (`select_items`) and `due_jobs`, which
`devops roadmap explain` prints, both call it. The delay after a failed check is a rule of its own
(`alternatives_retry.py`), and it holds an item whose check is due.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
)
from devops_cli.roadmap.body_hash import body_hashes, extract_section_and_outside
from devops_cli.roadmap.commit_title import commit_type
from devops_cli.roadmap.stores.store import AlternativesRecordKey, Item, as_utc

logger = logging.getLogger(__name__)

# The skip classes (#2946): the Conventional Commit types whose items ask for no tool, and a `fix`
# of an internal defect, which a Python traceback in the body shows.
_SKIP_COMMIT_TYPES: tuple[str, ...] = ("test", "docs", "refactor", "chore", "ci", "perf")
_STACK_TRACE_TEXT = "Traceback (most recent call last)"
_STACK_TRACE_CLASS = "fix-with-stack-trace"
_FIX_TYPE = "fix"


def skip_class_of(item: Item) -> str | None:
    """The skip class of `item`: its Conventional Commit type when the type is in the closed list,
    `fix-with-stack-trace` for a `fix` whose body holds a Python traceback, else None (#2946)."""
    kind = commit_type(item.title)
    if kind in _SKIP_COMMIT_TYPES:
        return kind
    if kind == _FIX_TYPE and _STACK_TRACE_TEXT in item.body:
        return _STACK_TRACE_CLASS
    return None


def recorded_time(item: Item, key: AlternativesRecordKey, name: str) -> datetime | None:
    """The time that the job record of `item` holds at `key`, or None when it holds none or the
    value is not a time."""
    recorded = item.job_record.get(key)
    if not recorded:
        return None
    try:
        return as_utc(datetime.fromisoformat(recorded))
    except ValueError:
        logger.warning(
            "The %s time recorded on #%d is not a time; the item is checked.", name, item.number
        )
        return None


def checked_at(item: Item) -> datetime | None:
    """When the job's last check of `item` ran, or None when it recorded none or the record is
    not a time."""
    return recorded_time(item, AlternativesRecordKey.CHECKED_AT, "check")


def _block_is_gone(item: Item) -> bool:
    """Whether the record of `item` holds a verdict and its body holds no block of the job. Refine
    reads that as no check and waits for one (`recorded_check`), so a check is due (#11968). Each
    written check puts the block back, so the item is due one time for a block that is gone."""
    if not item.job_record.get(AlternativesRecordKey.VERDICT):
        return False
    _, block = extract_section_and_outside(
        item.body, CONST_ROADMAP_ALTERNATIVES_START_MARKER, CONST_ROADMAP_ALTERNATIVES_END_MARKER
    )
    return block is None


def check_is_due(item: Item, *, recheck_days: int, now: datetime, adr_hash: str | None) -> bool:
    """Whether `item` has no check, or its check is old, or its text changed since, or its block is
    gone (#11968), or the ADRs `adr_hash` stands for differ from the ones that the check read
    (#4661). A skip class reads no ADR, and an `adr_hash` of None compares none."""
    checked = checked_at(item)
    if checked is None or now - checked > timedelta(days=recheck_days):
        return True
    record = item.job_record
    if record.get(AlternativesRecordKey.BODY_HASH) != body_hashes(item.body)[0]:
        return True
    if _block_is_gone(item):
        return True
    return (
        adr_hash is not None
        and record.get(AlternativesRecordKey.ADR_HASH) != adr_hash
        and skip_class_of(item) is None
    )


__all__ = ["check_is_due", "checked_at", "recorded_time", "skip_class_of"]
