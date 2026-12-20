"""The refine unit: `devops roadmap refine --job-item <n>` refines one item in its own pod (#4568).

The Service row selects the items that a round takes and submits one `roadmap-refine` Workflow for
each (`refine_submit`). The pod then judges its item again with the rules of a round: it refines
the item only when a round would still take it, so a unit that waited in the queue behind another
unit of the item makes no model call for work that is done. It writes what the selection owes the
item when the rules make it wait. The Service makes no refine model call (ADR 0049).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from devops_cli.exceptions.roadmap import ServiceStoppingError
from devops_cli.roadmap.refine.refine import RefinePlan, RefineWriter, plan_refine

if TYPE_CHECKING:
    from pathlib import Path

    from devops_cli.roadmap.stores.store import RoadmapStore


def run_refine_job(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path,
    job_item: int,
    actor: str | None,
    confirm: bool,
) -> RefinePlan:
    """Plan the unit of `job_item` and, with `confirm`, write its result.

    The item is written when it is done, as a round writes it, so a failed model call or write
    still fails the unit once the item is settled (`RefineWriter.raise_for_failures`). A body that
    changed between the read and the write stops the write and fails nothing: the next round reads
    the item again (ADR 0042). `actor` is the account that the unit acts as, whose own comments
    answer no owner question (#3077). Without `confirm`, the plan is a preview and nothing is
    written.
    """
    if not confirm:
        return plan_refine(
            store, repo=repo, source=source, job_item=job_item, actor=actor, item_traces=False
        )
    writer = RefineWriter(store, repo)
    try:
        plan = plan_refine(
            store,
            repo=repo,
            source=source,
            job_item=job_item,
            actor=actor,
            writer=writer,
            item_traces=False,
        )
        writer.write_waiting(plan)
    except ServiceStoppingError:
        writer.end()
        writer.raise_for_failures()
        raise
    writer.end()
    writer.raise_for_failures()
    return plan


__all__ = ["run_refine_job"]
