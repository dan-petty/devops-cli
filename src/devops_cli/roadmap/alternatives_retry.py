"""When the alternatives check takes an item again after a failed check (#2949, #11686).

A refused reply waits `roadmap.alternatives.retry_days`, because the same text probably gives the
same reply. A failure of the infrastructure, such as a failed call of the model provider, says
nothing about the item. So it waits the time of its class (`RETRY_AFTER`, 1 hour), for the first
`CONST_ROADMAP_ALTERNATIVES_EARLY_TRIES` failures in a row on one text of the item. A text that
causes the failure itself then waits as a refused reply does.

The wait of an urgent item is no shorter: with the 5 minutes of `URGENT_RETRY_AFTER`, a provider
that is down for 20 minutes would use each early try.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from devops_cli.config.constants import CONST_ROADMAP_ALTERNATIVES_EARLY_TRIES
from devops_cli.roadmap.body_hash import hash_text, text_of_a_person
from devops_cli.roadmap.failure import FailureClass, retry_after
from devops_cli.roadmap.job_result import INFRA_CLASSES
from devops_cli.roadmap.stores.store import AlternativesRecordKey, Item, as_utc

_CLASS_KEYS = (
    AlternativesRecordKey.FAILED_CLASS,
    AlternativesRecordKey.INFRA_FAILURES,
    AlternativesRecordKey.INFRA_FAILURES_BODY,
)


def _infra_failures(item: Item) -> int:
    """How many checks of the present text of `item` failed in a row on the infrastructure."""
    record = item.job_record
    recorded = record.get(AlternativesRecordKey.INFRA_FAILURES) or ""
    text = hash_text(text_of_a_person(item.body))
    if record.get(AlternativesRecordKey.INFRA_FAILURES_BODY) != text or not recorded.isdecimal():
        return 0
    return int(recorded)


def failure_class_marks(item: Item, failure_class: FailureClass | None) -> dict[str, str | None]:
    """The marks that a failed check of `item` writes for the next delay: the class of the failure
    and, for a failure of the infrastructure, the count of them on the present text."""
    marks: dict[str, str | None] = cleared_class_marks(item)
    if failure_class is not None:
        marks[AlternativesRecordKey.FAILED_CLASS] = failure_class.value
    if failure_class in INFRA_CLASSES:
        marks[AlternativesRecordKey.INFRA_FAILURES] = str(_infra_failures(item) + 1)
        marks[AlternativesRecordKey.INFRA_FAILURES_BODY] = hash_text(text_of_a_person(item.body))
    return marks


def cleared_class_marks(item: Item) -> dict[str, str | None]:
    """The marks that clear the keys of `failure_class_marks` that the record of `item` holds."""
    return {key: None for key in _CLASS_KEYS if key in item.job_record}


def retry_delay(item: Item, retry_days: int) -> timedelta:
    """The delay between the last failed check of `item` and its next try."""
    recorded = item.job_record.get(AlternativesRecordKey.FAILED_CLASS)
    early = _infra_failures(item) <= CONST_ROADMAP_ALTERNATIVES_EARLY_TRIES
    if recorded in INFRA_CLASSES and early:
        return retry_after(recorded)
    return timedelta(days=retry_days)


def retry_at(item: Item, retry_days: int) -> datetime | None:
    """The time from which a round takes `item` again after its failed check, also when it is past,
    or None when the record holds no failure or a value that is no time."""
    try:
        failed_at = datetime.fromisoformat(
            item.job_record.get(AlternativesRecordKey.FAILED_AT) or ""
        )
    except ValueError:
        return None
    return as_utc(failed_at) + retry_delay(item, retry_days)


__all__ = ["cleared_class_marks", "failure_class_marks", "retry_at", "retry_delay"]
