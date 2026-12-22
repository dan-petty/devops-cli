"""Weekly project brain upkeep: aggregate and improve tasks (#4693, ADR 0072 item 6, ADR 0048).

The weekly run reads `roadmap.brain.weekly_mode` (default `plan`). Mode `plan` logs what it would
do and sends no GitHub write, even when `--confirm` is passed. Mode `on` writes durable entries
under `roadmap:v1:brain-entries:<owner>/<name>` (never the legacy `brain-insights` key or a
tracker body view), searches open and closed issues for `devops-roadmap-insight:<id>` before it
files, and files at most 2 proposals a week through `devops roadmap intake`.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final
from urllib.parse import urlsplit

from devops_cli.config.constants import CONST_VALKEY_ROADMAP_PREFIX
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_BRAIN_WEEKLY_AGGREGATE_SECONDS,
    DEFAULT_ROADMAP_BRAIN_WEEKLY_AREA_CHECKS,
    DEFAULT_ROADMAP_BRAIN_WEEKLY_CAP_USD,
    DEFAULT_ROADMAP_BRAIN_WEEKLY_ENRICH,
    DEFAULT_ROADMAP_BRAIN_WEEKLY_PROPOSALS,
    RowMode,
)
from devops_cli.config.settings import BrainSignalRow, load_settings
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_visibility import Purpose, Reader, allowed_visibility
from devops_cli.roadmap.project_review.catalog import Catalog, load_catalog
from devops_cli.telemetry.instruments import BRAIN_PROPOSALS_TOTAL, emit

logger = logging.getLogger("devops_cli.roadmap.brain_weekly")

INSIGHT_MARKER_PREFIX: Final[str] = "devops-roadmap-insight:"
SPEND_ROW_AGGREGATE: Final[str] = "brain_aggregate"
SPEND_ROW_IMPROVE: Final[str] = "brain_improve"


def entries_key(repo: str) -> str:
    """Return the durable Valkey entries key for `repo` (never legacy `brain-insights`)."""
    return f"{CONST_VALKEY_ROADMAP_PREFIX}brain-entries:{repo}"


def public_insights_key(repo: str) -> str:
    """Return the public-only insights projection key for `repo` (#6599, Option A).

    Both `brain` (`~roadmap:v1:brain-*`) and `router` (`~roadmap:v1:brain-insight*`) already hold
    this key pattern, preserving the #9691 ACL boundary on `roadmap:v1:brain-entries*`.
    """
    return RepoRef(repo).valkey_key("brain-insight-public")


def _insight_issue_link(entry: Mapping[str, Any]) -> str:
    explicit = entry.get("issue_link")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()
    links = entry.get("links")
    if isinstance(links, list):
        for raw in links:
            if not isinstance(raw, str):
                continue
            item = raw.strip()
            if urlsplit(item).scheme in {"gh", "url", "http", "https"}:
                return item
    return ""


def _insight_score(entry: Mapping[str, Any]) -> float:
    raw = entry.get("score", 0.0)
    try:
        return float(raw)
    except TypeError, ValueError:
        return 0.0


def _insight_member_count(entry: Mapping[str, Any]) -> int:
    raw = entry.get("member_count")
    if raw is not None:
        try:
            return int(raw)
        except TypeError, ValueError:
            return 0
    members = entry.get("members")
    return len(members) if isinstance(members, list) else 0


def project_public_insight(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Project one approved public entry to the 7 non-body fields served by the read API."""
    return {
        "id": str(entry.get("identifier") or entry.get("id") or ""),
        "title": str(entry.get("title") or ""),
        "kind": str(entry.get("kind") or "insight"),
        "score": _insight_score(entry),
        "state": str(entry.get("state") or ""),
        "member_count": _insight_member_count(entry),
        "issue_link": _insight_issue_link(entry),
    }


def publish_public_insights(
    tier: Any,
    repo: str,
    entries: Sequence[Mapping[str, Any]],
) -> int:
    """Publish only `Purpose.PUBLIC`-admitted entries (no body) to `public_insights_key(repo)`.

    Replaces the whole hash atomically via a temporary key and `RENAME` (or deletes it when empty)
    so demoted, private, unapproved, or marked entries are removed immediately.
    """
    ref = RepoRef(repo)
    reader = Reader(
        origin=GateOrigin.CURATOR,
        client="brain-weekly",
        repo=ref.key,
        repo_public=True,
        purpose=Purpose.PUBLIC,
    )
    rule = allowed_visibility(reader, ref.key)
    projected: dict[str, str] = {}
    if rule is not None:
        for entry in entries:
            if not rule.admits(entry):
                continue
            item = project_public_insight(entry)
            if not item["id"]:
                continue
            projected[item["id"]] = json.dumps(item, sort_keys=True)

    target_key = public_insights_key(ref.key)
    if not projected:
        tier.delete(target_key)
        return 0

    temp_key = f"{target_key}:tmp"
    tier.delete(temp_key)
    tier.hset(temp_key, mapping=projected)
    tier.rename(temp_key, target_key)
    return len(projected)


def insight_marker(insight_id: str) -> str:
    """Return the dedupe marker placed in a hidden HTML comment of a filed proposal."""
    return f"{INSIGHT_MARKER_PREFIX}{insight_id}"


def resolve_weekly_mode(*, confirm: bool, configured: RowMode | None = None) -> RowMode:
    """Resolve the effective weekly mode: `--confirm` permits writes only when setting is `on`."""
    setting: RowMode = (
        configured if configured is not None else load_settings().roadmap.brain.weekly_mode
    )
    if not confirm:
        return "plan"
    return setting


@dataclass(frozen=True)
class SignalReading:
    """One signal value read through the fact catalog."""

    fact_id: str
    value: float | int | str | None
    status: str
    threshold: float | None = None
    period: str = "7d"
    over_threshold: bool = False


@dataclass(frozen=True)
class AggregateReport:
    """Summary of one weekly `aggregate` run (0 model calls)."""

    repo: str
    signals: tuple[SignalReading, ...]
    grades: tuple[Mapping[str, Any], ...] = ()
    attempt_evaluations: tuple[Mapping[str, Any], ...] = ()
    job_outcomes: tuple[Mapping[str, Any], ...] = ()
    model_calls: int = 0
    duration_seconds: float = 0.0
    over_time_bound: bool = False
    spend_row: str = SPEND_ROW_AGGREGATE

    def to_dict(self) -> dict[str, Any]:
        return {
            "task": "aggregate",
            "repo": self.repo,
            "signals": [s.__dict__ for s in self.signals],
            "grades": list(self.grades),
            "attempt_evaluations": list(self.attempt_evaluations),
            "job_outcomes": list(self.job_outcomes),
            "model_calls": self.model_calls,
            "duration_seconds": self.duration_seconds,
            "over_time_bound": self.over_time_bound,
            "spend_row": self.spend_row,
        }


@dataclass(frozen=True)
class InsightCandidate:
    """One insight considered by the weekly `improve` step."""

    id: str
    title: str
    members: tuple[str, ...]
    adr_path: str | None = None
    declined: bool = False
    declined_members: tuple[str, ...] = ()
    needs_enrichment: bool = False
    needs_area_check: bool = False
    qualifies_for_proposal: bool = False
    counts: Mapping[str, int] = field(default_factory=dict)

    @property
    def is_adr_conflict(self) -> bool:
        return bool(self.adr_path)

    @property
    def state(self) -> str:
        return "declined" if self.declined else "open"


@dataclass(frozen=True)
class PlannedWeeklyProposal:
    """One proposal planned or filed from an insight template (ids and counts only)."""

    insight_id: str
    title: str
    body: str
    labels: tuple[str, ...]
    marker: str
    adr_path: str | None = None


@dataclass(frozen=True)
class ImproveReport:
    """Summary of one weekly `improve` run."""

    repo: str
    mode: RowMode
    enriched: int = 0
    enriched_cut: int = 0
    area_checks: int = 0
    area_checks_cut: int = 0
    filed: tuple[PlannedWeeklyProposal, ...] = ()
    planned: tuple[PlannedWeeklyProposal, ...] = ()
    skipped_marked: tuple[str, ...] = ()
    deferred: tuple[str, ...] = ()
    declined: tuple[str, ...] = ()
    proposals_cut: int = 0
    budget_cut: bool = False
    spent_usd: float = 0.0
    duration_seconds: float = 0.0
    entries_key: str = ""
    spend_row: str = SPEND_ROW_IMPROVE

    def to_dict(self) -> dict[str, Any]:
        return {
            "task": "improve",
            "repo": self.repo,
            "mode": self.mode,
            "enriched": self.enriched,
            "enriched_cut": self.enriched_cut,
            "area_checks": self.area_checks,
            "area_checks_cut": self.area_checks_cut,
            "filed": [p.insight_id for p in self.filed],
            "planned": [p.insight_id for p in self.planned],
            "skipped_marked": list(self.skipped_marked),
            "deferred": list(self.deferred),
            "declined": list(self.declined),
            "proposals_cut": self.proposals_cut,
            "budget_cut": self.budget_cut,
            "spent_usd": self.spent_usd,
            "duration_seconds": self.duration_seconds,
            "entries_key": self.entries_key,
            "spend_row": self.spend_row,
        }


@dataclass(frozen=True)
class WeeklyReport:
    """Combined result of `devops roadmap brain weekly`."""

    mode: RowMode
    aggregate: AggregateReport
    improve: ImproveReport

    def to_dict(self) -> dict[str, Any]:
        return {
            "task": "weekly",
            "mode": self.mode,
            "aggregate": self.aggregate.to_dict(),
            "improve": self.improve.to_dict(),
        }


def run_signals(
    signals: Sequence[BrainSignalRow],
    *,
    read_fact: Callable[[str, str], tuple[float | int | str | None, str]],
    catalog: Catalog | None = None,
) -> tuple[SignalReading, ...]:
    """Read each configured signal row whose fact id exists in `catalog`.

    A new signal of an existing reader kind needs only one catalog entry and one signal row, with
    no code change.
    """
    loaded = catalog if catalog is not None else load_catalog()
    known_ids = {fact.id for fact in loaded.facts}
    readings: list[SignalReading] = []
    for row in signals:
        if row.fact_id not in known_ids:
            readings.append(
                SignalReading(
                    fact_id=row.fact_id,
                    value=None,
                    status="missing_catalog_fact",
                    threshold=row.threshold,
                    period=row.period,
                )
            )
            continue
        value, status = read_fact(row.fact_id, row.period)
        over = (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and row.threshold is not None
            and float(value) > row.threshold
        )
        readings.append(
            SignalReading(
                fact_id=row.fact_id,
                value=value,
                status=status,
                threshold=row.threshold,
                period=row.period,
                over_threshold=over,
            )
        )
    return tuple(readings)


def _default_read_fact(fact_id: str, period: str) -> tuple[float | int | str | None, str]:
    """Placeholder reader used when no live dispatcher is supplied in plan/dry runs."""
    del fact_id, period
    return None, "skipped"


def run_aggregate(
    repo: str,
    *,
    signals: Sequence[BrainSignalRow] | None = None,
    read_fact: Callable[[str, str], tuple[float | int | str | None, str]] = _default_read_fact,
    catalog: Catalog | None = None,
    grades: Sequence[Mapping[str, Any]] = (),
    attempt_evaluations: Sequence[Mapping[str, Any]] = (),
    job_outcomes: Sequence[Mapping[str, Any]] = (),
    max_seconds: int = DEFAULT_ROADMAP_BRAIN_WEEKLY_AGGREGATE_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> AggregateReport:
    """Run the weekly aggregate task with 0 model calls and record its duration."""
    started = clock()
    signal_rows = (
        tuple(signals) if signals is not None else tuple(load_settings().roadmap.brain.signals)
    )
    readings = run_signals(signal_rows, read_fact=read_fact, catalog=catalog)
    duration = max(0.0, clock() - started)
    over_bound = duration > max_seconds
    return AggregateReport(
        repo=repo,
        signals=readings,
        grades=tuple(grades),
        attempt_evaluations=tuple(attempt_evaluations),
        job_outcomes=tuple(job_outcomes),
        model_calls=0,
        duration_seconds=min(duration, float(max_seconds)) if not over_bound else duration,
        over_time_bound=over_bound,
    )


def proposal_body(insight: InsightCandidate) -> str:
    """Build a template-only proposal body using entry IDs and counts (never entry text)."""
    marker = insight_marker(insight.id)
    lines = [
        f"<!-- {marker} -->",
        "",
        "### Insight summary",
        "",
        f"- Insight ID: `{insight.id}`",
        f"- Members ({len(insight.members)}): {', '.join(f'`{m}`' for m in insight.members)}",
    ]
    if insight.adr_path:
        lines.append(f"- ADR path: `{insight.adr_path}`")
    if insight.counts:
        lines.append("")
        lines.append("### Counts")
        lines.append("")
        for key in sorted(insight.counts):
            lines.append(f"- `{key}`: {insight.counts[key]}")
    return "\n".join(lines)


def _update_declined(insight: InsightCandidate, closed_not_planned: set[str]) -> InsightCandidate:
    """Mark an insight `declined` when its proposal was closed as not planned until members change."""
    if insight.id in closed_not_planned:
        return InsightCandidate(
            id=insight.id,
            title=insight.title,
            members=insight.members,
            adr_path=insight.adr_path,
            declined=True,
            declined_members=insight.members,
            needs_enrichment=insight.needs_enrichment,
            needs_area_check=insight.needs_area_check,
            qualifies_for_proposal=insight.qualifies_for_proposal,
            counts=insight.counts,
        )
    if insight.declined and insight.declined_members != insight.members:
        return InsightCandidate(
            id=insight.id,
            title=insight.title,
            members=insight.members,
            adr_path=insight.adr_path,
            declined=False,
            declined_members=(),
            needs_enrichment=insight.needs_enrichment,
            needs_area_check=insight.needs_area_check,
            qualifies_for_proposal=insight.qualifies_for_proposal,
            counts=insight.counts,
        )
    return insight


def _write_entry_to_store(
    tier: Any,
    key: str,
    insight: InsightCandidate,
) -> None:
    """Write a durable entry record under `roadmap:v1:brain-entries:<owner>/<name>`."""
    payload = json.dumps(
        {
            "id": insight.id,
            "title": insight.title,
            "members": list(insight.members),
            "state": insight.state,
            "adr_path": insight.adr_path,
            "counts": dict(insight.counts),
        },
        sort_keys=True,
    )
    tier.hset(key, insight.id, payload)


def _emit_proposal_metric(outcome: str, count: int) -> None:
    if count > 0:
        emit(BRAIN_PROPOSALS_TOTAL, count, {"outcome": outcome})


def _plan_or_file_proposals(
    updated: Sequence[InsightCandidate],
    *,
    mode: RowMode,
    max_proposals: int,
    cap_usd: float,
    spent: float,
    proposal_cost_usd: float,
    search_marker: Callable[[str], bool] | None,
    file_proposal: Callable[[PlannedWeeklyProposal], None] | None,
) -> tuple[
    list[PlannedWeeklyProposal],
    list[PlannedWeeklyProposal],
    list[str],
    list[str],
    int,
    bool,
    float,
]:
    filed: list[PlannedWeeklyProposal] = []
    planned: list[PlannedWeeklyProposal] = []
    skipped_marked: list[str] = []
    deferred: list[str] = []
    proposals_cut = 0
    budget_cut = False

    for ins in updated:
        if ins.declined or not ins.qualifies_for_proposal:
            continue
        marker = insight_marker(ins.id)
        if search_marker is not None and search_marker(marker):
            skipped_marked.append(ins.id)
            continue
        if len(planned) >= max_proposals:
            deferred.append(ins.id)
            proposals_cut += 1
            continue
        if spent + proposal_cost_usd > cap_usd:
            budget_cut = True
            deferred.append(ins.id)
            break
        labels = ("type/docs",) if ins.is_adr_conflict else ()
        proposal = PlannedWeeklyProposal(
            insight_id=ins.id,
            title=ins.title,
            body=proposal_body(ins),
            labels=labels,
            marker=marker,
            adr_path=ins.adr_path,
        )
        planned.append(proposal)
        spent += proposal_cost_usd
        if mode == "on":
            if file_proposal is not None:
                file_proposal(proposal)
            filed.append(proposal)

    return filed, planned, skipped_marked, deferred, proposals_cut, budget_cut, spent


def run_improve(
    repo: str,
    *,
    insights: Sequence[InsightCandidate] = (),
    mode: RowMode = "plan",
    max_enrich: int = DEFAULT_ROADMAP_BRAIN_WEEKLY_ENRICH,
    max_area_checks: int = DEFAULT_ROADMAP_BRAIN_WEEKLY_AREA_CHECKS,
    max_proposals: int = DEFAULT_ROADMAP_BRAIN_WEEKLY_PROPOSALS,
    cap_usd: float = DEFAULT_ROADMAP_BRAIN_WEEKLY_CAP_USD,
    area_check_cost_usd: float = 0.0,
    proposal_cost_usd: float = 0.0,
    closed_not_planned_ids: set[str] | None = None,
    search_marker: Callable[[str], bool] | None = None,
    file_proposal: Callable[[PlannedWeeklyProposal], None] | None = None,
    enrich_entry: Callable[[InsightCandidate], None] | None = None,
    check_area: Callable[[InsightCandidate], None] | None = None,
    tier: Any = None,
    clock: Callable[[], float] = time.monotonic,
) -> ImproveReport:
    """Run the weekly improve step with hard caps, marker dedupe, declined state, and plan mode."""
    started = clock()
    target_key = entries_key(repo)
    updated = [_update_declined(ins, closed_not_planned_ids or set()) for ins in insights]
    declined_ids = tuple(ins.id for ins in updated if ins.declined)

    enrich_queue = [ins for ins in updated if ins.needs_enrichment]
    for ins in enrich_queue[:max_enrich]:
        if enrich_entry is not None:
            enrich_entry(ins)
    enriched = min(len(enrich_queue), max_enrich)
    enriched_cut = max(0, len(enrich_queue) - max_enrich)

    area_queue = [ins for ins in updated if ins.needs_area_check]
    spent = 0.0
    area_checks = 0
    budget_cut = False
    for ins in area_queue[:max_area_checks]:
        if spent + area_check_cost_usd > cap_usd:
            budget_cut = True
            break
        if check_area is not None:
            check_area(ins)
        spent += area_check_cost_usd
        area_checks += 1
    area_checks_cut = max(0, len(area_queue) - area_checks)

    (
        filed,
        planned,
        skipped_marked,
        deferred,
        proposals_cut,
        proposal_budget_cut,
        spent,
    ) = _plan_or_file_proposals(
        updated,
        mode=mode,
        max_proposals=max_proposals,
        cap_usd=cap_usd,
        spent=spent,
        proposal_cost_usd=proposal_cost_usd,
        search_marker=search_marker,
        file_proposal=file_proposal,
    )
    budget_cut = budget_cut or proposal_budget_cut

    if tier is not None:
        for ins in updated:
            _write_entry_to_store(tier, target_key, ins)

    if mode == "on":
        _emit_proposal_metric("accepted", len(filed))
    else:
        _emit_proposal_metric("planned_accept", len(planned))
        if proposals_cut:
            _emit_proposal_metric("planned_refused_cap", proposals_cut)

    logger.info(
        "brain weekly improve: repo=%s mode=%s enriched=%d enriched_cut=%d area_checks=%d "
        "area_checks_cut=%d planned=%d filed=%d skipped_marked=%d deferred=%d declined=%d "
        "budget_cut=%s spent_usd=%.4f",
        repo,
        mode,
        enriched,
        enriched_cut,
        area_checks,
        area_checks_cut,
        len(planned),
        len(filed),
        len(skipped_marked),
        len(deferred),
        len(declined_ids),
        budget_cut,
        spent,
    )
    return ImproveReport(
        repo=repo,
        mode=mode,
        enriched=enriched,
        enriched_cut=enriched_cut,
        area_checks=area_checks,
        area_checks_cut=area_checks_cut,
        filed=tuple(filed),
        planned=tuple(planned),
        skipped_marked=tuple(skipped_marked),
        deferred=tuple(deferred),
        declined=declined_ids,
        proposals_cut=proposals_cut,
        budget_cut=budget_cut,
        spent_usd=spent,
        duration_seconds=max(0.0, clock() - started),
        entries_key=target_key,
    )


def run_weekly(
    repo: str,
    *,
    confirm: bool = False,
    configured_mode: RowMode | None = None,
    insights: Sequence[InsightCandidate] = (),
    signals: Sequence[BrainSignalRow] | None = None,
    read_fact: Callable[[str, str], tuple[float | int | str | None, str]] = _default_read_fact,
    search_marker: Callable[[str], bool] | None = None,
    file_proposal: Callable[[PlannedWeeklyProposal], None] | None = None,
    tier: Any = None,
    clock: Callable[[], float] = time.monotonic,
) -> WeeklyReport:
    """Run aggregate then improve under `roadmap.brain.weekly_mode`."""
    settings = load_settings().roadmap.brain
    mode = resolve_weekly_mode(confirm=confirm, configured=configured_mode or settings.weekly_mode)
    agg = run_aggregate(repo, signals=signals, read_fact=read_fact, clock=clock)
    imp = run_improve(
        repo,
        insights=insights,
        mode=mode,
        max_enrich=settings.weekly_enrich,
        max_area_checks=settings.weekly_area_checks,
        max_proposals=settings.weekly_proposals,
        cap_usd=settings.weekly_cap_usd,
        search_marker=search_marker,
        file_proposal=file_proposal,
        tier=tier,
        clock=clock,
    )
    logger.info(
        "brain weekly: repo=%s mode=%s signals=%d filed=%d planned=%d spent_usd=%.4f budget_cut=%s",
        repo,
        mode,
        len(agg.signals),
        len(imp.filed),
        len(imp.planned),
        imp.spent_usd,
        imp.budget_cut,
    )
    return WeeklyReport(mode=mode, aggregate=agg, improve=imp)
