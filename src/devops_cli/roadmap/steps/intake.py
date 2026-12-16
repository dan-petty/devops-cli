"""`devops roadmap step intake`: run batch or scoped triage intake in one pod (#4567).

Runs the intake selection (at most `DEFAULT_ROADMAP_INTAKE_LIMIT` candidates in batch mode, or
the single `--item` in scoped mode), applies placements, restores reopened statuses, and runs
the premise step (#5508) with no git clone. Writes no `refine_due` stamp or due key (ADR 0049).
Scoped runs write no last-success timestamp and preserve every other entry of the intake record
(ADR 0077).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from devops_cli.config.constants import (
    CONST_ROADMAP_INTAKE_RECORD_FILENAME,
    CONST_ROADMAP_PREMISE_CAP,
)
from devops_cli.config.defaults import DEFAULT_ROADMAP_INTAKE_LIMIT
from devops_cli.config.settings import load_settings
from devops_cli.github.request_scope import request_scope
from devops_cli.roadmap.intake.intake import (
    IntakeApplied,
    apply_intake,
    apply_pending_placements,
    plan_intake,
    raise_for_failed_placements,
    start_candidate_counts,
)
from devops_cli.roadmap.intake.intake_model import build_intake_model
from devops_cli.roadmap.state_stores import IntakeRecordStore
from devops_cli.roadmap.status_sync import StatusFacts, write_status
from devops_cli.roadmap.steps.premise import run_premise
from devops_cli.roadmap.stores.store import GitHubState, Item, RoadmapStore

if TYPE_CHECKING:
    from collections.abc import Sequence

    from devops_cli.config.defaults import RowMode
    from devops_cli.roadmap.intake.intake_model import IntakeModel
    from devops_cli.valkey.client import ValkeyClient


@dataclass(frozen=True)
class IntakeStepReport:
    """Structured result line emitted by `devops roadmap step intake` (#4567)."""

    repo: str
    item: int | None = None
    status: str = "done"
    placed: int = 0
    placed_urgent: bool = False
    dry_run: bool = False

    def to_json(self) -> str:
        return json.dumps(
            {
                "job": "intake",
                "repo": self.repo,
                "item": self.item,
                "status": self.status,
                "placed": self.placed,
                "placed_urgent": self.placed_urgent,
                "dry_run": self.dry_run,
            },
            sort_keys=True,
        )


def dry_run_result(repo: str, *, item: int | None = None) -> IntakeStepReport:
    """Return a zero-request dry-run report."""
    return IntakeStepReport(repo=repo, item=item, status="dry_run", dry_run=True)


def _premise_mode() -> RowMode:
    return load_settings().roadmap.premise.mode


def _restore_reopened_statuses(store: RoadmapStore, items: Sequence[Item]) -> None:
    """Write Status New for open items holding a Priority label and no status/owner label."""
    for item in items:
        if item.state is GitHubState.OPEN and item.status is None and item.owner is None:
            write_status(store, item, StatusFacts(needs_refine=True))


def _default_repo_dir(repo: str) -> Path:
    from devops_cli.roadmap.run import _resolve_data_dir

    owner, _, name = repo.casefold().partition("/")
    return _resolve_data_dir() / "roadmap" / owner / name


def run_intake_step(
    store: RoadmapStore,
    *,
    repo: str,
    repo_dir: Path | None = None,
    item_number: int | None = None,
    limit: int = DEFAULT_ROADMAP_INTAKE_LIMIT,
    now: datetime | None = None,
    model: IntakeModel | None = None,
    valkey_client: ValkeyClient | None = None,
) -> IntakeStepReport:
    """Run batch (`item_number is None`) or scoped (`item_number is not None`) intake (#4567).

    Writes no `refine_due` stamp or due key, needs no git clone, and in scoped mode writes no
    last-success entry while preserving every other entry of the intake record (ADR 0077).
    """
    with request_scope(row="intake"):
        return _execute_intake_step(
            store,
            repo=repo,
            repo_dir=repo_dir,
            item_number=item_number,
            limit=limit,
            now=now,
            model=model,
            valkey_client=valkey_client,
        )


def _execute_intake_step(
    store: RoadmapStore,
    *,
    repo: str,
    repo_dir: Path | None = None,
    item_number: int | None = None,
    limit: int = DEFAULT_ROADMAP_INTAKE_LIMIT,
    now: datetime | None = None,
    model: IntakeModel | None = None,
    valkey_client: ValkeyClient | None = None,
) -> IntakeStepReport:
    moment = now or datetime.now(UTC)
    target_dir = repo_dir or _default_repo_dir(repo)
    record_path = target_dir / CONST_ROADMAP_INTAKE_RECORD_FILENAME
    intake_store = IntakeRecordStore(client=valkey_client)

    record = intake_store.read(repo, record_path)
    replayed_numbers = tuple(
        number
        for number, entry in record.waiting.items()
        if not entry.placed and entry.placement is not None
    )
    record, replayed = apply_pending_placements(store, record, repo=repo)
    if replayed.placed > 0 or replayed.failed:
        intake_store.write(repo, record, record_path)
        raise_for_failed_placements(replayed)

    active_model = model or build_intake_model()
    if item_number is not None:
        plan = plan_intake(
            store,
            repo=repo,
            model=active_model,
            issues=(item_number,),
            waiting=record.waiting,
            failed=record.failed,
            now=moment,
        )
        updated = record.merged(plan, moment)
        if updated != record:
            intake_store.write(repo, updated, record_path)
    else:
        newest = store.newest_issue_number()
        plan = plan_intake(
            store,
            repo=repo,
            model=active_model,
            limit=limit,
            waiting=record.waiting,
            failed=record.failed,
            now=moment,
        )
        updated = record.after(plan, moment, newest=newest, kept_placed=replayed_numbers)
        intake_store.write(repo, updated, record_path)

    start_candidate_counts(repo)
    applied = apply_intake(store, plan, repo=repo) if plan.has_writes else IntakeApplied()
    settled = updated.settled(plan, applied, moment)
    if settled != updated:
        intake_store.write(repo, settled, record_path)
    raise_for_failed_placements(applied)

    _restore_reopened_statuses(store, plan.reopened)
    mode = _premise_mode()
    if mode != "off" and (item_number is None or plan.has_writes):
        run_premise(store, repo=repo, mode=mode, limit=CONST_ROADMAP_PREMISE_CAP, now=moment)

    total_placed = replayed.placed + applied.placed
    urgent = (replayed.placed_urgent + applied.placed_urgent) > 0
    return IntakeStepReport(
        repo=repo,
        item=item_number,
        status="done",
        placed=total_placed,
        placed_urgent=urgent,
    )


__all__ = [
    "IntakeStepReport",
    "dry_run_result",
    "run_intake_step",
]
