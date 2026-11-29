"""The brain index of one repository in `valkey-roadmap`: its keys, its writes and its reads
(#4676, ADR 0023 section 3).

`RepoRef` builds each key (ADR 0022 section 5), so each holds the schema version `v1` and the
repository, and the ACL pattern `roadmap:v1:brain-*` of the user `brain` matches each:

| Key | Type | Holds | Ends |
| :--- | :--- | :--- | :--- |
| `roadmap:v1:brain-item:<owner>/<name>:<n>` | hash | the check of item `<n>` | TTL 45 days |
| `roadmap:v1:brain-tool:<owner>/<name>:<h16>` | hash | a tool and the items that name it | TTL 45 days |
| `roadmap:v1:brain-ref:<owner>/<name>:<h16>` | hash | a reference repository and its items | TTL 45 days |
| `roadmap:v1:brain-events:<owner>/<name>` | stream | one entry for each write, about 10,000 | TTL 45 days |
| `roadmap:v1:brain-sync:<owner>/<name>` | hash | the watermark of the sync | one owner, the sync |

`<h16>` is 16 hex characters of the hash of the canonical id of the tool, or of the URL of the
reference repository. Each write of a hash or of the stream sets its TTL again, so an entry that
no sync writes for 45 days goes. The stream is an audit trail only, and no job reads it as a
trigger.

**One item, one transaction.** `write` sends the item hash, the tool hash, each reference hash and
the stream entry in one WATCH/MULTI/EXEC through `watch_and_write` of the tier, so an entry is
whole, old or new. Each hash is written whole, so no field of an older check stays.

**The newer check wins.** The transaction watches the item key and reads the `checked_at` of the
entry that the index holds. When that time is newer than the one of the block, `write` sends no
command and the entry stays: a late copy of an issue from before its last check drops no check.
GitHub holds the durable copy, so in each other case the block replaces the entry.

**Fail soft.** Each command goes through the breaker of the tier. While the store does not
answer, a read gives None and a write does not occur, with no error (ADR 0023 section 2).

**Reads of entries.** `items` and `tools` read the hashes of items and tools whole, as the brain
digest of the alternatives check reads them (#4682). `held_entry` reads one item whole, with the
name and the URL of its tool and the URL of each of its references, as the brain service reads an
entry (#4671). An entry of another schema or with a value of a wrong form is no entry.
`item_entry_id` and `tool_entry_id` give the id of an entry in `alternatives.brain_used`: the kind
of its key and its last part, such as `item:7`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from itertools import chain
from typing import TYPE_CHECKING, Any, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_BRAIN_EVENTS_MAX_ENTRIES,
    CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS,
)
from devops_cli.roadmap.brain_entries import BrainEntry, reference_key_id, tool_key_id
from devops_cli.roadmap.stores.store import GitHubState, Verdict, as_utc

if TYPE_CHECKING:
    from devops_cli.github.repo_ref import RepoRef
    from devops_cli.valkey.cache import ValkeyCacheTier

# The version of the fields of each hash. A hash of another version is written again.
SCHEMA: Final[str] = "1"

_KIND_ITEM: Final[str] = "brain-item"
_KIND_TOOL: Final[str] = "brain-tool"
_KIND_REFERENCE: Final[str] = "brain-ref"
_KIND_EVENTS: Final[str] = "brain-events"
_KIND_SYNC: Final[str] = "brain-sync"
_CHECKED_AT: Final[str] = "checked_at"
# The kind of an entry in its id in `alternatives.brain_used` (#4682).
_ID_ITEM: Final[str] = "item"
_ID_TOOL: Final[str] = "tool"
# The most digits of an issue number in a field of the index. `int` refuses a text of more than
# 4,300 digits, and an issue number has far fewer.
_NUMBER_MAX_DIGITS: Final[int] = 10
# The characters of the id of a tool or of a reference in a key, which `brain_entries` builds: 16
# lowercase hex characters. A field that a person changed holds any text, so a word that is no id
# names no hash.
_KEY_ID_CHARS: Final[int] = 16
_KEY_ID_DIGITS: Final[frozenset[str]] = frozenset("0123456789abcdef")
# How many fields or keys one step of a scan asks the server for.
_SCAN_COUNT: Final[int] = 500

Command = tuple[Any, ...]


class Written(StrEnum):
    """What the write of one item did: `NEW` when the index held no entry of the item,
    `REPLACED` when the block replaced the entry, and `KEPT` when the index holds the entry of a
    newer check, or another writer changed the item during the write."""

    NEW = "new"
    REPLACED = "replaced"
    KEPT = "kept"


@dataclass(frozen=True)
class Related:
    """What the other checks of the repository say of one entry: its near items, the items that
    name its tool, and the items that link each of its reference repositories."""

    near: tuple[int, ...] = ()
    tool_items: tuple[int, ...] = ()
    reference_items: Mapping[str, tuple[int, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class Watermark:
    """Where the sync of a repository is: `changed` and `number` are the `updated_at` and the
    number of the last issue that it examined, and `synced_at` is when it last ended. Each is
    empty before the first sync."""

    changed: datetime | None = None
    number: int = 0
    synced_at: datetime | None = None


@dataclass(frozen=True)
class HeldItem:
    """What a reader takes of the entry of one item: the verdict and the time of its check, the
    canonical id of its tool (empty for a check with no tool), and its near items, the newest
    check first."""

    number: int
    verdict: Verdict
    checked_at: datetime
    tool_id: str
    near: tuple[int, ...]


@dataclass(frozen=True)
class HeldTool:
    """What a reader takes of the entry of one tool: its canonical id and the name that the newest
    check that named it wrote."""

    tool_id: str
    name: str


@dataclass(frozen=True)
class HeldEntry:
    """What a reader takes of the entry of one item whole: the verdict, the time and the state of
    its check, the canonical id of its tool with the name and the URL that the check wrote for it
    (each empty for a check with no tool), the URL of each of its reference repositories, and the
    entries that its check used."""

    number: int
    verdict: Verdict
    checked_at: datetime
    state: GitHubState
    tool_id: str
    tool_name: str
    tool_url: str
    refs: tuple[str, ...]
    uses: tuple[str, ...]


def item_entry_id(number: int) -> str:
    """The id of the entry of item `number` in `alternatives.brain_used`."""
    return f"{_ID_ITEM}:{number}"


def tool_entry_id(tool_id: str) -> str:
    """The id of the entry of the tool `tool_id` in `alternatives.brain_used`."""
    return f"{_ID_TOOL}:{tool_key_id(tool_id)}"


def _numbers(numbers: Sequence[int]) -> str:
    return " ".join(str(number) for number in numbers)


def _number(word: str) -> int | None:
    """The issue number that `word` gives: ASCII digits, at most `_NUMBER_MAX_DIGITS` of them;
    None for any other text. A person or another writer can change a field of the index, so no
    value makes the read raise."""
    if word.isascii() and word.isdecimal() and len(word) <= _NUMBER_MAX_DIGITS:
        return int(word)
    return None


def _time(text: str | None) -> datetime | None:
    """The time that `text` gives, a time with no zone as UTC; None when it gives none."""
    try:
        return as_utc(datetime.fromisoformat(text)) if text else None
    except ValueError:
        return None


def _is_newer(held: bytes | None, checked_at: datetime) -> bool:
    """Whether the `checked_at` that the index holds is a time after `checked_at`."""
    held_at = _time(held.decode("utf-8", "replace")) if held else None
    return held_at is not None and held_at > checked_at


def _held_item(number: int, fields: Mapping[str, str]) -> HeldItem | None:
    """The entry of item `number` that the fields of its hash give; None for a hash of another
    schema, or with a verdict or a time of a wrong form. A near item that is no number is left
    out."""
    checked_at = _time(fields.get(_CHECKED_AT))
    if fields.get("schema") != SCHEMA or checked_at is None:
        return None
    try:
        verdict = Verdict(fields.get("verdict", ""))
    except ValueError:
        return None
    words = fields.get("near", "").split()
    near = tuple(other for other in map(_number, words) if other is not None)
    return HeldItem(number, verdict, checked_at, fields.get("tool_id", ""), near)


def _is_key_id(word: str) -> bool:
    """Whether `word` has the form of the id of a tool or of a reference in a key."""
    return len(word) == _KEY_ID_CHARS and all(char in _KEY_ID_DIGITS for char in word)


def _tool_of(fields: Mapping[str, str], tool_id: str) -> tuple[str, str]:
    """The name and the URL that the hash of the tool `tool_id` gives; each empty for an item with
    no tool, and for a hash of another schema or of another id."""
    if not tool_id or fields.get("schema") != SCHEMA or fields.get("id") != tool_id:
        return ("", "")
    return (fields.get("name", ""), fields.get("url", ""))


def _held_entry(number: int, fields: Mapping[str, str]) -> HeldEntry | None:
    """The entry of item `number` that the fields of its hash give, with the ids of its references
    and no tool name or URL; None for a hash of another schema, or with a verdict, a state or a
    time of a wrong form. A reference word that is no key id is left out."""
    checked_at = _time(fields.get(_CHECKED_AT))
    if fields.get("schema") != SCHEMA or checked_at is None:
        return None
    try:
        verdict = Verdict(fields.get("verdict", ""))
        state = GitHubState(fields.get("state", ""))
    except ValueError:
        return None
    return HeldEntry(
        number=number,
        verdict=verdict,
        checked_at=checked_at,
        state=state,
        tool_id=fields.get("tool_id", ""),
        tool_name="",
        tool_url="",
        refs=tuple(word for word in fields.get("refs", "").split() if _is_key_id(word)),
        uses=tuple(fields.get("uses", "").split()),
    )


def _watermark_of(fields: Mapping[str, str]) -> Watermark:
    """The watermark that the fields of its hash give; empty for a hash of another schema or
    with a number that is no issue number."""
    number = _number(fields.get("number", "0"))
    if fields.get("schema") != SCHEMA or number is None:
        return Watermark()
    return Watermark(
        changed=_time(fields.get("changed")),
        number=number,
        synced_at=_time(fields.get("synced_at")),
    )


class BrainIndex:
    """The brain index of the repository `repo` through `tier`, the tier of `valkey-roadmap`."""

    def __init__(self, tier: ValkeyCacheTier, repo: RepoRef) -> None:
        self._tier = tier
        self._repo = repo

    def write(self, entry: BrainEntry, related: Related) -> Written | None:
        """Write the keys of the item of `entry` and its stream entry in one transaction, unless
        the index holds the entry of a newer check; None when the store does not answer."""
        held: list[bytes | None] = []

        def decide(checked_at: bytes | None) -> Sequence[Command]:
            held.append(checked_at)
            return [] if _is_newer(checked_at, entry.checked_at) else self._commands(entry, related)

        written = self._tier.watch_and_write(self._item_key(entry.number), _CHECKED_AT, decide)
        if written is None:
            return None
        if not written:
            return Written.KEPT
        return Written.NEW if held[0] is None else Written.REPLACED

    def watermark(self) -> Watermark | None:
        """The watermark of the sync, empty before the first sync; None when the store does not
        answer."""
        fields = self._fields(self._sync_key)
        return None if fields is None else _watermark_of(fields)

    def items(self, numbers: Iterable[int]) -> dict[int, HeldItem] | None:
        """The entry of each item of `numbers` that the index holds. An item with no entry, and
        an entry of another schema or with a value of a wrong form, are not in the result. None
        when the store does not answer."""
        found: dict[int, HeldItem] = {}
        for number in numbers:
            fields = self._fields(self._item_key(number))
            if fields is None:
                return None
            if (held := _held_item(number, fields)) is not None:
                found[number] = held
        return found

    def tools(self, tool_ids: Iterable[str]) -> dict[str, HeldTool] | None:
        """The entry of each tool of `tool_ids`, canonical ids, that the index holds. A tool with
        no entry, and an entry of another schema or of another id, are not in the result. None
        when the store does not answer."""
        found: dict[str, HeldTool] = {}
        for tool_id in tool_ids:
            fields = self._fields(self._repo.valkey_key(_KIND_TOOL, tool_key_id(tool_id)))
            if fields is None:
                return None
            if fields.get("schema") == SCHEMA and fields.get("id") == tool_id:
                found[tool_id] = HeldTool(tool_id, fields.get("name", ""))
        return found

    def held_entry(self, number: int) -> HeldEntry | None:
        """The entry of item `number` whole, with the name and the URL of its tool and the URL of
        each of its references; None for an item with no entry, for a hash of another schema or
        with a value of a wrong form, and while the store does not answer."""
        fields = self._fields(self._item_key(number))
        held = None if fields is None else _held_entry(number, fields)
        if held is None:
            return None
        tool = self._tool_fields(held.tool_id)
        refs = self._reference_urls(held.refs)
        if tool is None or refs is None:
            return None
        name, url = _tool_of(tool, held.tool_id)
        return replace(held, tool_name=name, tool_url=url, refs=refs)

    def advance(self, watermark: Watermark) -> bool:
        """Write `watermark`; False when the store does not answer. A watermark with no place
        writes the time of the sync only, and the place of the earlier write stays. The key has no
        TTL: the sync is its one owner."""
        fields = {"schema": SCHEMA}
        if watermark.changed is not None:
            fields |= {"changed": watermark.changed.isoformat(), "number": str(watermark.number)}
        if watermark.synced_at is not None:
            fields["synced_at"] = watermark.synced_at.isoformat()
        return self._tier.hset(self._sync_key, fields) is not None

    def item_keys(self) -> list[str] | None:
        """The key of each item entry of the repository, in order; None when the store does not
        answer. The pattern holds the whole repository part and the `:` after it, so it finds no
        key of a repository with a longer name."""
        pattern = f"{self._repo.valkey_key(_KIND_ITEM)}:*"
        keys: set[str] = set()
        cursor = 0
        while True:
            step = self._tier.scan(cursor, pattern, _SCAN_COUNT)
            if step is None:
                return None
            cursor, found = step
            keys.update(found)
            if cursor == 0:
                return sorted(keys)

    def _fields(self, key: str) -> dict[str, str] | None:
        """Each field of the hash at `key` as text, none for a key that the store does not hold;
        None when the store does not answer."""
        fields: dict[str, bytes] = {}
        cursor = 0
        while True:
            step = self._tier.hscan(key, cursor, _SCAN_COUNT)
            if step is None:
                return None
            cursor, found = step
            fields |= found
            if cursor == 0:
                return {name: value.decode("utf-8", "replace") for name, value in fields.items()}

    @property
    def _sync_key(self) -> str:
        return self._repo.valkey_key(_KIND_SYNC)

    def _tool_fields(self, tool_id: str) -> dict[str, str] | None:
        """Each field of the hash of the tool `tool_id`, empty for an item with no tool and for a
        key that the store does not hold; None when the store does not answer."""
        if not tool_id:
            return {}
        return self._fields(self._repo.valkey_key(_KIND_TOOL, tool_key_id(tool_id)))

    def _reference_urls(self, ids: Sequence[str]) -> tuple[str, ...] | None:
        """The URL of each reference hash of `ids`, in order; None when the store does not answer.
        A reference with no entry, of another schema, or with no URL is left out."""
        urls: list[str] = []
        for ident in ids:
            fields = self._fields(self._repo.valkey_key(_KIND_REFERENCE, ident))
            if fields is None:
                return None
            if fields.get("schema") == SCHEMA and fields.get("url"):
                urls.append(fields["url"])
        return tuple(urls)

    def _item_key(self, number: int) -> str:
        return self._repo.valkey_key(_KIND_ITEM, str(number))

    def _commands(self, entry: BrainEntry, related: Related) -> list[Command]:
        """The commands of the transaction of `entry`: each hash with its TTL, then the entry of
        the stream with its bound and its TTL."""
        checked_at = entry.checked_at.isoformat()
        item = {
            "schema": SCHEMA,
            "verdict": entry.verdict.value,
            "tool_id": entry.tool_id,
            "refs": " ".join(reference_key_id(url) for url in entry.refs),
            "near": _numbers(related.near),
            _CHECKED_AT: checked_at,
            "body_hash": entry.body_hash,
            "adr_hash": entry.adr_hash,
            "state": entry.state.value,
            "uses": " ".join(entry.uses),
        }
        hashes = [(self._item_key(entry.number), item)]
        if entry.tool_id:
            tool = {
                "schema": SCHEMA,
                "id": entry.tool_id,
                "url": entry.tool_url,
                "name": entry.tool_name,
                _CHECKED_AT: checked_at,
                "items": _numbers(related.tool_items),
            }
            hashes.append((self._repo.valkey_key(_KIND_TOOL, tool_key_id(entry.tool_id)), tool))
        for url in entry.refs:
            reference = {
                "schema": SCHEMA,
                "url": url,
                _CHECKED_AT: checked_at,
                "items": _numbers(related.reference_items.get(url, ())),
            }
            hashes.append(
                (self._repo.valkey_key(_KIND_REFERENCE, reference_key_id(url)), reference)
            )
        event = {
            "item": str(entry.number),
            "verdict": entry.verdict.value,
            "tool_id": entry.tool_id,
            _CHECKED_AT: checked_at,
        }
        events_key = self._repo.valkey_key(_KIND_EVENTS)
        bound = ("MAXLEN", "~", CONST_ROADMAP_BRAIN_EVENTS_MAX_ENTRIES, "*")
        return [
            *chain.from_iterable(_hash_write(key, fields) for key, fields in hashes),
            ("XADD", events_key, *bound, *chain.from_iterable(event.items())),
            ("EXPIRE", events_key, CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS),
        ]


def _hash_write(key: str, fields: Mapping[str, str]) -> list[Command]:
    """The two commands that write the hash at `key` whole and set its TTL again."""
    return [
        ("HSET", key, *chain.from_iterable(fields.items())),
        ("EXPIRE", key, CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS),
    ]


__all__ = [
    "SCHEMA",
    "BrainIndex",
    "HeldEntry",
    "HeldItem",
    "HeldTool",
    "Related",
    "Watermark",
    "Written",
    "item_entry_id",
    "tool_entry_id",
]
