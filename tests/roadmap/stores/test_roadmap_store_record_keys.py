"""The key type of `JobRecord` finds the enum of a key with one lookup (#11437).

A read of a key that asks one enum after the other calls each enum class that does not hold the
key, and each such call raises. `Enum._missing_` runs for each of these calls, so the tests count
them there.
"""

from __future__ import annotations

import warnings
from collections import Counter
from datetime import UTC, datetime
from enum import Enum, StrEnum
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from devops_cli.roadmap.stores import store
from devops_cli.roadmap.stores.store import (
    GitHubState,
    IssueRecord,
    ItemField,
    JobRecord,
    decode_job_record,
    item_of,
)

FAMILIES: tuple[type[StrEnum], ...] = tuple(
    value
    for name, value in vars(store).items()
    if (name.endswith("RecordKey") and isinstance(value, type)) or value is ItemField
)
KEYS = tuple(key for family in FAMILIES for key in family)
FULL_RECORD: dict[str, Any] = {key.value: f"value of {key.value}" for key in KEYS}


def _issue(job_record: dict[str, Any]) -> IssueRecord:
    return IssueRecord(
        number=1,
        url="https://github.com/example/demo/issues/1",
        title="fix(demo): read the keys",
        state=GitHubState.OPEN,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        updated_at=datetime(2026, 1, 2, tzinfo=UTC),
        job_record=job_record,
    )


@pytest.fixture
def failed_lookups(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, object]]:
    """The calls of an enum class with a value that it does not hold."""
    failed: list[tuple[str, object]] = []

    def missing(cls: type[Enum], value: object) -> None:
        failed.append((cls.__name__, value))

    monkeypatch.setattr(Enum, "_missing_", classmethod(missing))
    return failed


def test_a_read_of_a_full_record_calls_no_enum_that_does_not_hold_the_key(
    failed_lookups: list[tuple[str, object]],
) -> None:
    snapshot = _issue(FULL_RECORD).model_dump_json()

    item_of(IssueRecord.model_validate_json(snapshot))

    assert failed_lookups == []


@pytest.mark.parametrize("family", FAMILIES, ids=lambda family: family.__name__)
def test_each_key_reads_to_the_member_of_its_family(family: type[StrEnum]) -> None:
    held = {key.value: "text" for key in family}

    assert [(type(key), key) for key in decode_job_record(held)] == [
        (family, key) for key in family
    ]


def test_a_record_is_the_same_after_json() -> None:
    record = _issue(FULL_RECORD)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        text = record.model_dump_json()

    read = IssueRecord.model_validate_json(text)

    assert read == record
    assert [type(key) for key in read.job_record] == [type(key) for key in KEYS]


def test_a_key_of_another_version_is_left_out_of_a_record_block() -> None:
    assert decode_job_record({"later.key": "text", ItemField.STATUS.value: "Ready"}) == {
        ItemField.STATUS: "Ready"
    }


def test_the_type_refuses_a_key_that_no_family_holds() -> None:
    with pytest.raises(ValidationError, match=r"later\.key"):
        TypeAdapter(JobRecord).validate_python({"later.key": "text"})


def test_no_two_families_hold_the_same_key() -> None:
    held = Counter(key.value for key in KEYS)

    assert [key for key, count in held.items() if count > 1] == []
