"""The pending record of a brain proposal: its strict form and the checks of the accept step
(#11885, #11904, #11905).

`propose` (`devops_cli.roadmap.brain_store`) writes each pending record, but it is not the only
writer: the store user of the endpoint can write the pending hashes of the workstations directly.

**One form for each reader.** `read_field` reads one field of a pending hash through a strict model
of the form that `propose` writes. The accept step, each brain read and the gauges of the pending
hashes use it, so one damaged record costs that record only. The names of the client and of the
harness, the ids and the marks have a closed form, because an entry and a log line hold them.

**One set of limits.** `check_record` gives the request that a record came from to `check_request`,
which runs the checks of `propose` that read no store. So the accept step holds no copy of a limit.
It does not make the rev again, because the rev of a waiting record can come from an older rule.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Annotated, Any, Final

import pydantic
from pydantic import BaseModel, ConfigDict, Field, field_validator

from devops_cli.exceptions.validation import ValidationError
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_store import (
    ID_RE,
    MARKS,
    RECORD,
    SCHEMA,
    WORKSTATION_CALLER,
    Adapter,
    Caller,
    Note,
    ProposalRequest,
    RequestCheck,
    check_request,
)

# The most characters of a time: the longest form of `datetime.isoformat`.
_TIME_CHARS: Final[int] = 32


def _one_of(names: Iterable[str]) -> str:
    """The pattern of a text that is one of `names`."""
    return f"^(?:{'|'.join(re.escape(name) for name in names)})$"


_Text = Annotated[str, Field(min_length=1)]
_Id = Annotated[str, Field(pattern=f"^{ID_RE.pattern}$")]
_Mark = Annotated[str, Field(pattern=_one_of(MARKS))]
# Pydantic refuses half of a surrogate pair only in a text with a length limit. No output can encode
# such a text.
_STRICT: Final = ConfigDict(strict=True, frozen=True, str_min_length=0)


class _Provenance(BaseModel):
    """Who sent a proposal. The writer copies each name to the entry, so another name is damage."""

    model_config = ConfigDict(**_STRICT, extra="forbid")

    client: Annotated[str, Field(pattern="^[a-z0-9-]{1,32}$")]
    harness: Annotated[str, Field(pattern="^[a-z0-9-]{0,32}$")]
    session: Annotated[str, Field(pattern=f"^(?:{ID_RE.pattern})?$")]
    adapter: Annotated[str, Field(pattern=_one_of([WORKSTATION_CALLER.harness, *Adapter]))]
    repository: str = ""


class PendingRecord(BaseModel):
    """The fields of a pending record that a reader or the writer function uses, each in the form
    that `propose` writes. A field with a default is one that `propose` leaves out of some."""

    model_config = _STRICT

    record_schema: int = Field(alias="schema")
    id: _Id
    identifier: _Text
    rev: Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
    op: _Text
    scope: _Text
    origin_class: _Text
    created_at: datetime
    kind: str
    title: str
    body: str
    author: str
    sources: list[str]
    provenance: _Provenance
    gate_private: bool
    marks: list[_Mark]
    security: bool = False
    valid_from: datetime | None = None
    review_by: datetime | None = None
    target_rev: str = ""
    other: str = ""
    other_rev: str = ""
    topic: str = ""
    variants: list[dict[str, str | list[str]]] = Field(default_factory=list)

    @field_validator("created_at", "valid_from", "review_by", mode="before")
    @classmethod
    def _moment(cls, value: Any) -> datetime:
        """The time that `value` gives, a time with no zone as UTC. Any other value raises. Python
        takes each character between the date and the time, and a reader shows the raw text."""
        if not isinstance(value, str) or len(value) > _TIME_CHARS:
            raise ValueError("the value is no time")
        if not (value.isascii() and value.isprintable()):
            raise ValueError("the value is no time")
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


_FIELDS: Final = frozenset(
    field.alias or name for name, field in PendingRecord.model_fields.items()
)


@dataclass(frozen=True)
class PendingField:
    """What one field of a pending hash holds: the JSON object, its checked fields, or None with the
    name of the first `wrong` one. The name is empty for a value that is no record."""

    record: Mapping[str, Any]
    held: PendingRecord | None
    wrong: str = ""

    @property
    def is_newer(self) -> bool:
        """Whether a newer release wrote the record, in a form that this release may not read."""
        schema = self.record.get("schema")
        return isinstance(schema, int) and schema > SCHEMA

    @property
    def is_damaged(self) -> bool:
        """Whether the record has another form than the one of `propose`, and no newer schema."""
        return self.held is None and not self.is_newer

    def known(self) -> dict[str, Any]:
        """The fields of the record that the model checks. No reader shows another one."""
        return {name: value for name, value in self.record.items() if name in _FIELDS}


def read_field(name: str, raw: bytes | str, origin: GateOrigin, scope: str) -> PendingField:
    """The field `name` of the pending hash of `origin` in `scope`. The id, the scope and the origin
    of its record are those of the place that holds it, and its author is its client."""
    try:
        record = json.loads(raw)
    except ValueError, RecursionError:
        record = None
    if not isinstance(record, dict):
        return PendingField({}, None)
    try:
        held = PendingRecord.model_validate(record)
    except pydantic.ValidationError as exc:
        location = exc.errors(include_url=False, include_input=False)[0]["loc"]
        return PendingField(record, None, str(location[0]))
    place = {
        "id": name,
        "scope": scope.casefold(),
        "origin_class": origin.value,
        "author": held.provenance.client,
    }
    wrong = next((field for field, value in place.items() if getattr(held, field) != value), "")
    return PendingField(record, None if wrong else held, wrong)


def _note(held: PendingRecord) -> Note | None:
    """The note that a record holds, or None for a record with no field of one."""
    source = held.provenance
    adapter = Adapter(source.adapter) if source.adapter in Adapter else None
    dates = (held.valid_from, held.review_by)
    if not (source.repository or adapter or held.security or any(dates)):
        return None
    return Note(source.repository, None, adapter, *dates, security=held.security)


def _request(held: PendingRecord) -> ProposalRequest:
    """The request that `propose` made the record from. `ValidationError` for a record that no
    request gives."""
    return ProposalRequest(
        op=held.op,
        kind=held.kind,
        scope=held.scope,
        title=held.title,
        body=held.body,
        identifier=held.identifier,
        topic=held.topic,
        sources=tuple(held.sources),
        schema=held.record_schema,
        target_rev=held.target_rev,
        other=held.other,
        other_rev=held.other_rev,
        note=_note(held),
    )


def check_record(held: PendingRecord) -> RequestCheck:
    """Check a waiting record of a workstation or of the curator as `propose` checks its request.
    The marks are those of the record and of its text, so a check adds one and takes none. The rev
    is the one of the text, and not the one that the record claims. The record of a job has no
    caller here: a review decides it."""
    source = held.provenance
    try:
        request = _request(held)
    except ValidationError:
        return RequestCheck("link" if held.op == RECORD else "schema")
    caller = Caller(GateOrigin(held.origin_class), source.client, harness=source.harness)
    found = check_request(caller, request)
    if found.rule:
        return found
    if not ID_RE.fullmatch(held.identifier):
        return RequestCheck("identifier")
    if held.variants:
        return RequestCheck("schema")
    marks = tuple(mark for mark in MARKS if mark in (*held.marks, *found.marks))
    return replace(found, marks=marks, gate_private=held.gate_private or found.gate_private)


def shown_id(text: str) -> str:
    """`text` when it has the form of an id, else an empty text: a log line prints no other."""
    return text if ID_RE.fullmatch(text) else ""


__all__ = ["PendingField", "PendingRecord", "check_record", "read_field", "shown_id"]
