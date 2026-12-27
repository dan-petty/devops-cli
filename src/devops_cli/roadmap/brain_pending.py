"""The pending record of a brain proposal in its strict form (#11885).

`propose` (`devops_cli.roadmap.brain_store`) writes each pending record, but it is not the only
writer: the store user of the endpoint can write the pending hashes of the workstations directly.
`read_field` reads one field of a pending hash through a model of the form that `propose` writes.
The accept step and the gauges of the pending hashes use it, so both leave out the same records.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_store import SCHEMA

_Name = Annotated[str, Field(min_length=1)]


class PendingRecord(BaseModel):
    """The fields of a pending record that the accept step and the writer function read, each in the
    form that `propose` writes. A field with a default is one that `propose` leaves out of some."""

    # Pydantic refuses half of a surrogate pair only in a text with a length limit. No output can
    # encode such a text.
    model_config = ConfigDict(strict=True, frozen=True, str_min_length=0)

    record_schema: int = Field(alias="schema")
    id: _Name
    identifier: _Name
    rev: _Name
    op: _Name
    scope: _Name
    origin_class: _Name
    created_at: datetime
    kind: str
    title: str
    body: str
    author: str
    sources: list[str]
    provenance: dict[str, str]
    gate_private: bool
    marks: list[str]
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
        """The time that `value` gives, a time with no zone as UTC. Any other value raises."""
        if not isinstance(value, str):
            raise ValueError("the value is no text")
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


@dataclass(frozen=True)
class PendingField:
    """What one field of a pending hash holds: the JSON object, and its checked fields, or None with
    the name of the first `wrong` one. The name is empty for a value that is no record."""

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


def read_field(name: str, raw: bytes | str, origin: GateOrigin, scope: str) -> PendingField:
    """The field `name` of the pending hash of `origin` in `scope`. The id, the scope and the origin
    class of its record must be those of the place that holds it."""
    try:
        record = json.loads(raw)
    except ValueError, RecursionError:
        record = None
    if not isinstance(record, dict):
        return PendingField({}, None)
    try:
        held = PendingRecord.model_validate(record)
    except ValidationError as exc:
        location = exc.errors(include_url=False, include_input=False)[0]["loc"]
        return PendingField(record, None, str(location[0]))
    place = {"id": name, "scope": scope.casefold(), "origin_class": origin.value}
    wrong = next((field for field, value in place.items() if getattr(held, field) != value), "")
    return PendingField(record, None if wrong else held, wrong)


__all__ = ["PendingField", "PendingRecord", "read_field"]
