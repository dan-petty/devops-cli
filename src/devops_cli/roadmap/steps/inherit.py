"""The roadmap step `inherit`: propagate blocker priority transitively (#5510).

Rules:
- An open blocker of a P0 item or of 2 or more P1 items inherits P0 (`priority/p0-critical`).
- An open blocker of a P1 item or of 2 or more P2 items inherits P1 (`priority/p1-high`).
- Transitive via one topological pass (`graphlib.TopologicalSorter`) over open blocked-by links.
- Never lowers a priority label, and keeps a person's lower while `inherit.source` names every
  contributing source item.
- Cycles in open blocked-by links fail with a typed stop (`status="stopped"`, `error_class="cycle"`)
  and write nothing.
- Raises write only `ItemField.PRIORITY` plus `inherit.source` and `inherit.at` and one comment
  naming the contributing source items (no Status, Owner, Value, Effort, or supervise resource).
- Raises to P0 increment `ROADMAP_P0_INFLOW_TOTAL` with `source="inherit"`.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from graphlib import CycleError, TopologicalSorter
from typing import TYPE_CHECKING, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_CRITICAL_PRIORITY,
    CONST_ROADMAP_P0_PRIORITY,
    CONST_ROADMAP_P1_PRIORITY,
    CONST_ROADMAP_P2_PRIORITY,
    CONST_ROADMAP_P3_PRIORITY,
)
from devops_cli.roadmap.refine.refine import own_blockers
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    CommentTarget,
    JobComment,
)
from devops_cli.roadmap.stores.store import GitHubState, InheritRecordKey, ItemField
from devops_cli.telemetry.instruments import ROADMAP_P0_INFLOW_TOTAL, emit

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import Item, RoadmapStore

_PRIORITY_RANK: Final[Mapping[str | None, int]] = {
    CONST_ROADMAP_CRITICAL_PRIORITY: 0,
    CONST_ROADMAP_P0_PRIORITY: 0,
    CONST_ROADMAP_P1_PRIORITY: 1,
    CONST_ROADMAP_P2_PRIORITY: 2,
    CONST_ROADMAP_P3_PRIORITY: 3,
}
_RANK_TO_PRIORITY: Final[Mapping[int, str]] = {
    0: CONST_ROADMAP_CRITICAL_PRIORITY,
    1: CONST_ROADMAP_P1_PRIORITY,
}


@dataclass(frozen=True)
class InheritRaise:
    """One priority raise planned or applied by `run_inherit` (#5510)."""

    issue: int
    from_priority: str | None
    to_priority: str
    sources: tuple[int, ...]

    def to_dict(self) -> dict[str, object]:
        """Serialize raise details for JSON result output."""
        return {
            "issue": self.issue,
            "from": self.from_priority,
            "to": self.to_priority,
            "sources": list(self.sources),
        }


@dataclass(frozen=True)
class InheritResult:
    """Single JSON result line emitted by `devops roadmap step inherit` (#5510)."""

    repo: str
    status: str = "done"
    dry_run: bool = False
    raised: tuple[InheritRaise, ...] = ()
    error_class: str | None = None
    error: str | None = None

    def to_json(self) -> str:
        """Render the single-line JSON result."""
        payload: dict[str, object] = {
            "job": "inherit",
            "repo": self.repo,
            "status": self.status,
            "dry_run": self.dry_run,
            "raised": [entry.to_dict() for entry in self.raised],
        }
        if self.error_class is not None:
            payload["error_class"] = self.error_class
        if self.error is not None:
            payload["error"] = self.error
        return json.dumps(payload)


def _rank_of(priority: str | None) -> int:
    return _PRIORITY_RANK.get(priority, 3)


def _recorded_sources(raw: str | None) -> frozenset[str]:
    if not raw:
        return frozenset()
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


def _merge_sources(recorded: Iterable[str], contributing: Sequence[int]) -> str:
    combined = {s for s in recorded} | {str(n) for n in contributing}
    return ",".join(sorted(combined, key=lambda val: (0, int(val)) if val.isdigit() else (1, val)))


def _inherited_target(
    blocked_open: Sequence[int], eff_rank: Mapping[int, int]
) -> tuple[int | None, tuple[int, ...]]:
    """Compute `(target_rank, contributing_sources)` from the open items a blocker blocks."""
    p0_sources = tuple(num for num in blocked_open if eff_rank.get(num, 3) == 0)
    if p0_sources:
        return 0, p0_sources
    p1_sources = tuple(num for num in blocked_open if eff_rank.get(num, 3) == 1)
    if len(p1_sources) >= 2:
        return 0, p1_sources
    if p1_sources:
        return 1, p1_sources
    p2_sources = tuple(num for num in blocked_open if eff_rank.get(num, 3) == 2)
    if len(p2_sources) >= 2:
        return 1, p2_sources
    return None, ()


def _raise_comment(from_priority: str | None, to_priority: str, sources: Sequence[int]) -> str:
    refs = ", ".join(f"#{n}" for n in sources)
    prior = from_priority or "unset"
    return f"Priority raised from {prior} to {to_priority} because this issue blocks {refs}."


def _build_inverse_graph(
    store: RoadmapStore, items_by_num: Mapping[int, Item]
) -> dict[int, set[int]]:
    """Return `{blocker: {blocked_open_items}}` for every open item with blockers."""
    blocks: dict[int, set[int]] = defaultdict(set)
    for rec in store.issues():
        if (
            rec.state is not GitHubState.OPEN
            or rec.blocked_by <= 0
            or rec.number not in items_by_num
        ):
            continue
        for blocker in own_blockers(store.blocked_by(rec.number, service_repos=())):
            if blocker in items_by_num:
                blocks[blocker].add(rec.number)
    return blocks


def dry_run_result(repo: str) -> InheritResult:
    """Return zero-request `--dry-run` result when no store is installed."""
    return InheritResult(repo=repo, status="done", dry_run=True)


def run_inherit(
    store: RoadmapStore,
    *,
    repo: str = "",
    dry_run: bool = False,
    now: datetime | None = None,
) -> InheritResult:
    """Evaluate and apply priority inheritance across open blockers of `store` (#5510)."""
    open_items = store.open_items()
    items_by_num = {item.number: item for item in open_items}
    blocks = _build_inverse_graph(store, items_by_num)
    if not blocks:
        return InheritResult(repo=repo, status="done", dry_run=dry_run)

    try:
        order = list(TopologicalSorter(blocks).static_order())
    except CycleError as exc:
        return InheritResult(
            repo=repo,
            status="stopped",
            dry_run=dry_run,
            error_class="cycle",
            error=f"Cycle detected in open blocked-by links: {exc}",
        )

    eff_rank: dict[int, int] = {num: _rank_of(item.priority) for num, item in items_by_num.items()}
    timestamp = (now or datetime.now(UTC)).isoformat()
    raises: list[InheritRaise] = []

    for blocker in order:
        item = items_by_num.get(blocker)
        blocked_open = sorted(blocks.get(blocker, ()))
        if item is None or not blocked_open:
            continue
        target_rank, contributing = _inherited_target(blocked_open, eff_rank)
        current_rank = eff_rank[blocker]
        if target_rank is None or target_rank >= current_rank:
            continue
        recorded = _recorded_sources(item.job_record.get(InheritRecordKey.SOURCE))
        if {str(s) for s in contributing} <= recorded:
            continue

        target_priority = _RANK_TO_PRIORITY[target_rank]
        merged_sources = _merge_sources(recorded, contributing)
        if not dry_run:
            store.set_field(
                item,
                ItemField.PRIORITY,
                target_priority,
                marks={
                    InheritRecordKey.SOURCE: merged_sources,
                    InheritRecordKey.AT: timestamp,
                },
            )
            store.job_comment(
                CommentTarget.issue(blocker),
                JobComment(
                    job=CommentJob.INHERIT,
                    key=CommentJob.INHERIT.value,
                    kind=CommentKind.EVENT,
                    body=_raise_comment(item.priority, target_priority, contributing),
                    facts={
                        "from": item.priority,
                        "to": target_priority,
                        "sources": list(contributing),
                    },
                ),
            )
            if target_priority == CONST_ROADMAP_CRITICAL_PRIORITY:
                emit(ROADMAP_P0_INFLOW_TOTAL, 1, {"source": "inherit"})

        eff_rank[blocker] = target_rank
        raises.append(
            InheritRaise(
                issue=blocker,
                from_priority=item.priority,
                to_priority=target_priority,
                sources=contributing,
            )
        )

    return InheritResult(
        repo=repo,
        status="done",
        dry_run=dry_run,
        raised=tuple(raises),
    )


__all__ = [
    "InheritRaise",
    "InheritResult",
    "dry_run_result",
    "run_inherit",
]
