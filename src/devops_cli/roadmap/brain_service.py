"""The brain service: the ranked search of the project brain, the read of one entry, and the local
tier that answers while `valkey-roadmap` does not (#4671, ADR 0023).

The brain index of the alternatives results (`devops_cli.roadmap.brain_index`) holds one hash for
the check of each item of a repository. The CLI, the MCP domain and the job toolsets read it
through this module, so the rank, the fallback and the repository scope live in one place:

- **The scope.** `RepoRef` builds each key with the repository, so a search reads the items of one
  repository only: an entry of another repository never matches.
- **The rank.** `search_brain` reads each item entry whole, with the name and the URL of its tool
  and the URL of each of its references, and keeps the entries that name the text: an entry that
  names the text in its tool first, then one that names it in a reference URL, then one that names
  it in its verdict. The newest check comes first, then the lowest number. The text is compared
  as lowercase words, so `Token-budget` and `token budget` are the same text.
- **The tiers.** A search reads the shared tier of `valkey-roadmap` (`roadmap_state_tier`). It
  keeps its last result in the local tier of the process, and while the store does not answer,
  that result answers, marked `local`. With no such result the search gives no entry and marks
  the brain index `unavailable`, so a reader tells a miss from an outage. A process that names no
  `roadmap.state.url`, as on a workstation, has no shared tier and reads the local tier alone.

**Fail soft.** Each read of the index gives None while the store does not answer, and no command
raises (ADR 0023 section 2).
"""

from __future__ import annotations

import re
import threading
from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.brain_index import BrainIndex, HeldEntry, item_entry_id
from devops_cli.roadmap.stores.store import GitHubState, Verdict
from devops_cli.valkey.cache import roadmap_state_tier

# The tier that answered a search: the shared `valkey-roadmap`, the local tier of the process, and
# none, which marks the brain index unavailable.
_TIER_SHARED: Final[str] = "shared"
_TIER_LOCAL: Final[str] = "local"
_TIER_UNAVAILABLE: Final[str] = "unavailable"
# How well an entry names the text of a search: its tool, a reference URL, and its verdict.
_SCORE_TOOL: Final[int] = 3
_SCORE_REFERENCE: Final[int] = 2
_SCORE_VERDICT: Final[int] = 1
# The most digits of the number of an item key. `int` refuses a text of more than 4,300 digits.
_NUMBER_MAX_DIGITS: Final[int] = 10
# How many results of a search the local tier of the process keeps, the oldest left out first.
_LOCAL_SEARCH_MAX_ENTRIES: Final[int] = 32
_WORD: Final[re.Pattern[str]] = re.compile(r"[a-z0-9]+")

# The local tier of the process: the last result of each search of each repository.
_LOCAL_SEARCHES: OrderedDict[tuple[str, str], BrainSearch] = OrderedDict()
_LOCAL_LOCK = threading.Lock()


@dataclass(frozen=True)
class BrainRecord:
    """One brain entry as a reader takes it: the check of an item with its verdict, its time and
    the state of the item, the tool that the check found with its canonical id, its name and its
    URL (each empty for a check with no tool), the URL of each reference repository, and the
    entries that the check used."""

    number: int
    verdict: Verdict
    checked_at: datetime
    state: GitHubState
    tool_id: str
    tool_name: str
    tool_url: str
    refs: tuple[str, ...]
    uses: tuple[str, ...]

    @property
    def sources(self) -> tuple[str, ...]:
        """The URL of the tool and of each reference repository: where the entry comes from."""
        return tuple(dict.fromkeys(url for url in (self.tool_url, *self.refs) if url))

    def value(self) -> dict[str, Any]:
        """The entry as the JSON of a command holds it."""
        return {
            "number": self.number,
            "verdict": self.verdict.value,
            "checked_at": self.checked_at.isoformat(),
            "state": self.state.value,
            "tool": {"id": self.tool_id, "name": self.tool_name, "url": self.tool_url},
            "sources": list(self.sources),
            "uses": list(self.uses),
        }


@dataclass(frozen=True)
class BrainSearch:
    """What a search gave: the entries in rank order, and the tier that answered, which is
    `shared`, `local` or `unavailable`."""

    records: tuple[BrainRecord, ...] = ()
    tier: str = _TIER_UNAVAILABLE

    def value(self) -> dict[str, Any]:
        """The search as the JSON of a command holds it."""
        return {"records": [record.value() for record in self.records], "tier": self.tier}


def _normalized(text: str) -> str:
    """`text` in lowercase words joined by one space, so that `Token-budget` and `token budget`
    are the same text."""
    return " ".join(_WORD.findall(text.lower()))


def _number(word: str) -> int | None:
    """The number that `word` gives: ASCII digits, at most `_NUMBER_MAX_DIGITS` of them; None for
    any other text. A person can change a key or a field of the index, so no value makes the read
    raise."""
    if word.isascii() and word.isdecimal() and len(word) <= _NUMBER_MAX_DIGITS:
        return int(word)
    return None


def _key_number(key: str) -> int | None:
    """The number of the item of an item key, such as `roadmap:v1:brain-item:acme/widgets:7`; None
    for any other text."""
    return _number(key.rpartition(":")[2])


def _item_number(entry_id: str) -> int | None:
    """The number of the item of an entry id, such as `item:7`; None for an id of another kind and
    for a text that is no id of an item."""
    _, _, word = entry_id.partition(":")
    number = _number(word)
    return number if number is not None and entry_id == item_entry_id(number) else None


def _record(held: HeldEntry) -> BrainRecord:
    """The record that the entry `held` gives."""
    return BrainRecord(
        number=held.number,
        verdict=held.verdict,
        checked_at=held.checked_at,
        state=held.state,
        tool_id=held.tool_id,
        tool_name=held.tool_name,
        tool_url=held.tool_url,
        refs=held.refs,
        uses=held.uses,
    )


def _score(text: str, record: BrainRecord) -> int:
    """How well `record` names the text `text`, which `_normalized` gave: its tool first, then a
    reference URL, then its verdict, and 0 for an entry that names none of them."""
    if not text:
        return 0
    for score, values in (
        (_SCORE_TOOL, (record.tool_id, record.tool_name, record.tool_url)),
        (_SCORE_REFERENCE, record.refs),
        (_SCORE_VERDICT, (record.verdict.value,)),
    ):
        if text in _normalized(" ".join(values)):
            return score
    return 0


def _ranked(text: str, records: Iterable[BrainRecord]) -> list[BrainRecord]:
    """The records that name `text`, in rank order: an entry that names the tool first, then one
    that names a reference URL, then its verdict, the newest check first, then the lowest number.
    An entry that names none of them is left out."""
    query = _normalized(text)
    scored = [(score, record) for record in records if (score := _score(query, record)) > 0]
    scored.sort(key=lambda pair: (-pair[0], -pair[1].checked_at.timestamp(), pair[1].number))
    return [record for _, record in scored]


def brain_index_for(repo: str) -> BrainIndex | None:
    """The brain index of `repo` over the tier of `valkey-roadmap`; None when the process has no
    such tier, as on a workstation that names no `roadmap.state.url`."""
    tier = roadmap_state_tier()
    return None if tier is None else BrainIndex(tier, RepoRef(repo))


def _shared_records(repo: str) -> tuple[BrainRecord, ...] | None:
    """The entry of each item of `repo` that the brain index holds, whole; None when the process
    has no tier of `valkey-roadmap`, and while the store does not answer."""
    index = brain_index_for(repo)
    keys = None if index is None else index.item_keys()
    if index is None or keys is None:
        return None
    found: list[BrainRecord] = []
    for key in keys:
        number = _key_number(key)
        held = None if number is None else index.held_entry(number)
        if held is not None:
            found.append(_record(held))
    return tuple(found)


def _remember(key: tuple[str, str], found: BrainSearch) -> None:
    """Keep `found` as the last result of the search of `key` in the local tier of the process, and
    leave the oldest result out above `_LOCAL_SEARCH_MAX_ENTRIES`."""
    with _LOCAL_LOCK:
        _LOCAL_SEARCHES[key] = found
        _LOCAL_SEARCHES.move_to_end(key)
        while len(_LOCAL_SEARCHES) > _LOCAL_SEARCH_MAX_ENTRIES:
            _LOCAL_SEARCHES.popitem(last=False)


def _local_search(key: tuple[str, str]) -> BrainSearch:
    """The last result of the search of `key` in the local tier of the process, marked `local`;
    no entry and the mark `unavailable` when the tier holds no result."""
    with _LOCAL_LOCK:
        cached = _LOCAL_SEARCHES.get(key)
        if cached is None:
            return BrainSearch()
        _LOCAL_SEARCHES.move_to_end(key)
        return BrainSearch(cached.records, _TIER_LOCAL)


def search_brain(text: str, repo: str) -> BrainSearch:
    """The entries of `repo` that name `text`, in rank order and with their sources, from the
    shared tier of `valkey-roadmap`. While the store does not answer, the last result of the same
    search of this process answers, marked `local`; with no such result the search gives no entry
    and marks the brain index `unavailable`."""
    key = (repo, _normalized(text))
    records = _shared_records(repo)
    if records is None:
        return _local_search(key)
    found = BrainSearch(tuple(_ranked(text, records)), _TIER_SHARED)
    _remember(key, found)
    return found


def read_brain_entry(entry_id: str, repo: str) -> BrainRecord | None:
    """The entry of `entry_id`, such as `item:7`, in `repo`, with its sources; None for an id of
    another kind, for an item that the index holds no entry for, and while the store does not
    answer."""
    number = _item_number(entry_id)
    index = brain_index_for(repo)
    held = None if number is None or index is None else index.held_entry(number)
    return None if held is None else _record(held)


def reset_local_searches() -> None:
    """Empty the local tier of the process, as a new process starts; a test starts each case with
    an empty local tier."""
    with _LOCAL_LOCK:
        _LOCAL_SEARCHES.clear()


__all__ = [
    "BrainRecord",
    "BrainSearch",
    "brain_index_for",
    "read_brain_entry",
    "reset_local_searches",
    "search_brain",
]
