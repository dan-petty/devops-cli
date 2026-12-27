"""The proposals of jobs that the daily review of the project brain decides (#11863).

A stage run and an implement run can propose a lesson, and flag an entry of their digest as wrong
(#9695). A proposal waits in `roadmap:v1:brain-pending-job:<owner>/<name>` for 7 days. The accept
step does not read this hash, because one run proves little. This module gives the review what more
than one run says, and takes out what the review decided.

**Who agrees.** A second attempt of an item is a run of its own, and the implement run of the item is
one more. They all read the same text and work on the same code. So the items count, and not the
runs. A run that a person started names no item, and counts as itself.

**What a flag means.** A run writes only to the scope of its repository, also when the entry is in
the owner scope. So a flag means the entry of the scope of its run, and else the entry of the owner.

**What goes after a verdict.** The runs that the review read, and no more: a run that came during the
call keeps its text, and the field keeps its end.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from devops_cli.github.repo_ref import item_of_run
from devops_cli.roadmap.brain_evidence import folded
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_proposals import PendingProposal, pending_proposals
from devops_cli.roadmap.brain_store import OWNER_SCOPE, h16, settle_job

# The items that must agree on a lesson or on a flag.
_AGREE: Final[int] = 2

type Flags = Mapping[tuple[str, str], JobGroup]


class _Variant(BaseModel):
    """A variant of a pending record. The text of a run in `unread` had no place in the record."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    rev: str
    body: str
    runs: tuple[str, ...]
    title: str = ""
    unread: tuple[str, ...] = ()


_VARIANTS: Final = TypeAdapter(tuple[_Variant, ...])


@dataclass(frozen=True)
class JobText:
    """One text of a topic, the runs that sent it, and their items."""

    rev: str
    title: str
    body: str
    runs: tuple[str, ...]
    items: frozenset[tuple[str, int | str]]

    def quotes(self, quote: str) -> bool:
        """Whether the text holds `quote`."""
        wanted = folded(quote)
        return bool(wanted) and wanted in folded(f"{self.title}\n{self.body}")


@dataclass(frozen=True)
class JobGroup:
    """The lessons of one topic, or the flags on one entry, as the store held them at the read: the
    `texts`, the pending `fields` by scope and id, and the runs of each rev that a verdict settles."""

    scope: str
    identifier: str
    kind: str
    topic: str
    texts: tuple[JobText, ...]
    fields: tuple[tuple[str, str], ...]
    runs: Mapping[str, frozenset[str]]

    @property
    def items(self) -> int:
        """The count of the items that sent a text of the group."""
        return len(items_of(self.texts))

    @property
    def is_shared(self) -> bool:
        """Whether more than one item sent a text of the group."""
        return self.items >= _AGREE

    def agreeing(self, numbers: Collection[int]) -> tuple[JobText, ...]:
        """The texts with these numbers, from 1, or none when a number is no text or when they come
        from one item only."""
        wanted = set(numbers)
        found = tuple(text for number, text in enumerate(self.texts, 1) if number in wanted)
        return found if len(found) == len(wanted) and len(items_of(found)) >= _AGREE else ()

    def record(self) -> dict[str, Any]:
        """The topic in the form of an entry: what the model, the gate and the reader of the files
        get of it. It names no run."""
        return {
            "kind": self.kind,
            "topic": self.topic,
            "variants": [
                {
                    "number": number,
                    "title": text.title,
                    "body": text.body,
                    "items": len(text.items),
                }
                for number, text in enumerate(self.texts, 1)
            ],
            "scope": self.scope,
            "visibility": "private",
            "rev": h16(*sorted(self.runs)),
        }

    def is_held(self) -> bool:
        """Whether the store still holds each text. A purge can take one away during the call."""
        held = [
            proposal
            for scope in dict.fromkeys(scope for scope, _ in self.fields)
            for proposal in _proposals(scope)
            if (scope, proposal.id) in self.fields
        ]
        return bool(held) and self.runs.keys() <= _group(held).runs.keys()

    def settle(self) -> None:
        """Take the judged runs out of the store."""
        for scope, name in self.fields:
            settle_job(scope, name, self.runs)


def items_of(texts: Iterable[JobText]) -> frozenset[tuple[str, int | str]]:
    """The items that sent `texts`, each with its scope. A run with no item counts as itself."""
    return frozenset(item for text in texts for item in text.items)


def _variants(proposal: PendingProposal) -> tuple[_Variant, ...]:
    """The variants of a pending record, or none for a record with another form."""
    try:
        return _VARIANTS.validate_python(proposal.record.get("variants", ()))
    except ValidationError:
        return ()


def _proposals(scope: str) -> list[PendingProposal]:
    """The pending proposals of jobs in `scope`, the oldest first, each one time: a scan can give a
    field again. A record with another form stays out, and ends with its TTL."""
    found = {held.id: held for held in pending_proposals(scope, origins=(GateOrigin.JOB,))}
    return [held for held in found.values() if _variants(held)]


def _group(proposals: Sequence[PendingProposal]) -> JobGroup:
    """The texts of `proposals` as one group. Two runs that write at the same moment can make two
    records of one topic. A text whose own runs are judged is no text of the group."""
    texts: dict[str, JobText] = {}
    runs: dict[str, frozenset[str]] = {}
    for proposal in proposals:
        for variant in _variants(proposal):
            rev, held = variant.rev, texts.get(variant.rev)
            read = tuple(run for run in variant.runs if run not in variant.unread)
            texts[rev] = JobText(
                rev,
                held.title if held else variant.title or proposal.title,
                variant.body,
                (*held.runs, *read) if held else read,
                frozenset((proposal.scope, item_of_run(run) or run) for run in read)
                | (held.items if held else frozenset()),
            )
            runs[rev] = runs.get(rev, frozenset()) | frozenset(variant.runs)
    first = proposals[0]
    return JobGroup(
        scope=first.scope,
        identifier=first.identifier,
        kind=first.kind,
        topic=str(first.record.get("topic", "")),
        texts=tuple(text for text in texts.values() if text.runs),
        fields=tuple((proposal.scope, proposal.id) for proposal in proposals),
        runs=runs,
    )


def job_proposals(
    entries: Mapping[str, Mapping[str, Mapping[str, Any]]],
) -> tuple[list[JobGroup], Flags]:
    """The topics of jobs, and the flags by scope and id of their entry. `entries` holds the entries
    of each scope of the review."""
    topics: dict[tuple[str, str], list[PendingProposal]] = {}
    flags: dict[tuple[str, str], list[PendingProposal]] = {}
    for scope in entries:
        for proposal in _proposals(scope) if scope != OWNER_SCOPE else ():
            name = proposal.identifier
            if proposal.op == "add":
                topics.setdefault((scope, name), []).append(proposal)
            elif proposal.op == "wrong":
                held = [at for at in (scope, OWNER_SCOPE) if name in entries.get(at, {})]
                flags.setdefault((held[0] if held else scope, name), []).append(proposal)
    return (
        [_group(found) for found in topics.values()],
        {target: _group(found) for target, found in flags.items()},
    )


__all__ = ["Flags", "JobGroup", "JobText", "items_of", "job_proposals"]
