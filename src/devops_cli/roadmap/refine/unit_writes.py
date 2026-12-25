"""The writes that the refine unit of one item may make (#10265, ADR 0061).

The phases that hold the App key read the output of the model phases as data. `UnitWrites` is the
store that they write through: it passes each read on, and it applies a write only when its kind is
in `UNIT_WRITE_CAPS`, its target is the item of the unit or an issue that the unit filed for a
deferred part of the item, and the count of that kind is below its cap. It refuses each other
write with `PhaseOutputError` before a request goes to GitHub.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Mapping
from functools import partial
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, cast

from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.roadmap.stores import store as roadmap_store

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import RoadmapStore

logger = logging.getLogger(__name__)

# The kinds of write of a refine unit, each with the most of them that one unit makes. An item has
# one Status write and one comment, and its record takes the check-out, the check-in, the marks
# of the round and one mark for each deferred part. Each of the at most 3 deferred parts (#2423)
# is one new issue with its fields, its Priority and one comment of intake.
UNIT_WRITE_CAPS: Final[Mapping[str, int]] = MappingProxyType(
    {
        "set_marks": 12,
        "set_field": 4,
        "set_fields": 3,
        "job_comment": 4,
        "create_issue": 3,
        "label_issue": 6,
        "set_title": 3,
    }
)
# Each other write of `RoadmapStore`: the unit declares none of them.
REFUSED_WRITES: Final[frozenset[str]] = frozenset(
    {
        "add_blocked_by",
        "add_sub_issue",
        "close",
        "close_milestone",
        "comment",
        "delete_branch",
        "edit_comment",
        "edit_milestone",
        "person_comment",
        "unlabel_issue",
        "write_issue_body",
    }
)


class UnitWrites:
    """The roadmap `store` for the unit of `item`: its reads, and its capped writes."""

    def __init__(self, store: RoadmapStore, item: int | None) -> None:
        self._store = store
        self._targets = set() if item is None else {item}
        self._counts: Counter[str] = Counter()
        self._others: dict[str, UnitWrites] = {}

    @classmethod
    def of(cls, store: RoadmapStore, item: int) -> RoadmapStore:
        """The store of the unit of `item` over `store`. It has each method of the store."""
        return cast("RoadmapStore", cls(store, item))

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._store, name)
        if name in UNIT_WRITE_CAPS or name in REFUSED_WRITES:
            return partial(self._write, name, found)
        return found

    def of_repository(self, repo: str) -> RoadmapStore:
        """The store of another repository, which holds no item of the unit: a write there goes
        to an issue that the unit filed for a deferred part (#8458)."""
        if repo not in self._others:
            other = UnitWrites(roadmap_store.get_roadmap_store(repo), None)
            other._counts = self._counts
            self._others[repo] = other
        return cast("RoadmapStore", self._others[repo])

    def adopt(self, number: int) -> None:
        """Let the unit write to issue `number`: a stopped unit filed it for the same deferred
        part, and intake found it by its title and body (#2218)."""
        self._targets.add(number)

    def _write(self, kind: str, write: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        cap = UNIT_WRITE_CAPS.get(kind, 0)
        if not cap:
            raise _refused(kind, "the unit does not declare this kind of write")
        if kind != "create_issue":
            target = args[0] if isinstance(args[0], int) else args[0].number
            if target not in self._targets:
                raise _refused(kind, f"#{target} is not the item of the unit")
        if self._counts[kind] >= cap:
            raise _refused(kind, f"the unit made {cap} of them already")
        self._counts[kind] += 1
        done = write(*args, **kwargs)
        if kind == "create_issue":
            self._targets.add(done.number)
        return done


def _refused(kind: str, reason: str) -> PhaseOutputError:
    message = f"The refine unit refused the write `{kind}`: {reason}."
    logger.warning(message)
    return PhaseOutputError(message)


__all__ = ["REFUSED_WRITES", "UNIT_WRITE_CAPS", "UnitWrites"]
