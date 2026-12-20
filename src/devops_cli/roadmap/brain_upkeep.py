"""Daily project brain upkeep tasks: repair, consolidate, evaluate, and daily (#4687)."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from valkey.exceptions import ValkeyError

from devops_cli.config.constants import (
    CONST_EXIT_TEMPFAIL,
    CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS,
    CONST_VALKEY_ROADMAP_PREFIX,
)
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_BRAIN_CONSOLIDATE_MAX_CHANGES,
    DEFAULT_ROADMAP_BRAIN_DAILY_CAP_USD,
    DEFAULT_ROADMAP_BRAIN_EVALUATE_MAX_ENTRIES,
    DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_DELETE,
    DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_LINKS,
    DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD,
    RowMode,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.lang import MESSAGES
from devops_cli.roadmap import consolidate as consolidate_job
from devops_cli.roadmap.brain_audit import (
    BrainRunResult,
    StopMonitor,
    assert_tier_reachable,
    audit_change,
    count_removed_keys,
    key_ttl,
    record_task_metrics,
    rename_rebuild,
    scan_keys,
    write_run_record,
)
from devops_cli.roadmap.brain_entries import (
    BrainEntry,
    checked_entry,
    entry_of,
    reference_key_id,
    tool_key_id,
)
from devops_cli.roadmap.brain_index import SCHEMA
from devops_cli.roadmap.brain_store import OWNER_SCOPE, expire_entries, write_canary
from devops_cli.roadmap.consolidate import Edges
from devops_cli.roadmap.stores.store import IssueRecord, Item, RoadmapStore
from devops_cli.valkey.cache import roadmap_state_tier, shared_cache_tier

logger = logging.getLogger("devops_cli.roadmap.brain")

_STALE_SCORE_THRESHOLD = 2.0


def open_brain_tiers() -> tuple[Any, Any]:
    """Open and verify `valkey-roadmap` and `valkey-devops` tiers, raising `ValkeyError` on failure."""
    brain_tier = roadmap_state_tier()
    devops_tier = shared_cache_tier()
    assert_tier_reachable(brain_tier)
    assert_tier_reachable(devops_tier)
    return brain_tier, devops_tier


def _resolve_mode(mode: RowMode | None) -> RowMode:
    """Resolve active RowMode for brain tasks, defaulting from settings (`plan`)."""
    return mode or load_settings().roadmap.brain.mode


def _data_dir() -> Path:
    """The data folder of the run, where the consolidate job keeps its plan file."""
    from devops_cli.core.repo import resolve_data_path

    return resolve_data_path(load_settings().data.dir)


def _entry_for_block(block: Item | IssueRecord) -> BrainEntry | None:
    """Decode `BrainEntry` from an `Item` or `IssueRecord` without extra GitHub requests."""
    if isinstance(block, IssueRecord):
        return entry_of(block)
    return checked_entry(
        block.number,
        block.state,
        block.body,
        {str(k): v for k, v in block.job_record.items()},
    )


def _rebuild_from_blocks(
    tier: Any,
    repo_ref: RepoRef,
    blocks: Sequence[Item | IssueRecord],
    monitor: StopMonitor,
    now: datetime,
) -> bool:
    """Rebuild `brain-item`, `brain-tool`, and `brain-ref` via temp keys and RENAME."""
    if tier is None or not blocks:
        return True
    tool_items: dict[str, list[int]] = {}
    tool_meta: dict[str, tuple[str, str, str]] = {}
    ref_items: dict[str, list[int]] = {}
    ref_meta: dict[str, tuple[str, str]] = {}
    items_payload: list[tuple[Item | IssueRecord, BrainEntry]] = []
    for item in sorted(blocks, key=lambda it: it.number):
        entry = _entry_for_block(item)
        if entry is None:
            continue
        items_payload.append((item, entry))
        if entry.tool_id:
            tool_items.setdefault(entry.tool_id, []).append(item.number)
            tool_meta[entry.tool_id] = (
                entry.tool_url,
                entry.tool_name,
                entry.checked_at.isoformat(),
            )
        for url in entry.refs:
            ref_items.setdefault(url, []).append(item.number)
            ref_meta[url] = (url, entry.checked_at.isoformat())
    return _write_rebuilt_keys(
        tier, repo_ref, items_payload, tool_items, tool_meta, ref_items, ref_meta, monitor, now
    )


def _clear_removed_members(
    tier: Any, repo_ref: RepoRef, active_tools: set[str], active_refs: set[str]
) -> None:
    """Clear `items` on tool/ref keys whose items no longer name them after block movement."""
    for kind, active_ids in (
        ("brain-tool", {tool_key_id(t) for t in active_tools}),
        ("brain-ref", {reference_key_id(u) for u in active_refs}),
    ):
        for key in scan_keys(tier, f"{repo_ref.valkey_key(kind)}:*"):
            ident = key.rsplit(":", 1)[-1]
            if ident not in active_ids and hasattr(tier, "hset"):
                tier.hset(key, {"items": ""})


def _write_rebuilt_keys(
    tier: Any,
    repo_ref: RepoRef,
    items_payload: Sequence[tuple[Item | IssueRecord, BrainEntry]],
    tool_items: Mapping[str, list[int]],
    tool_meta: Mapping[str, tuple[str, str, str]],
    ref_items: Mapping[str, list[int]],
    ref_meta: Mapping[str, tuple[str, str]],
    monitor: StopMonitor,
    now: datetime,
) -> bool:
    """Write rebuilt item, tool, and reference hashes using temp keys + RENAME and transactions."""
    _clear_removed_members(tier, repo_ref, set(tool_items), set(ref_items))
    for _item, entry in items_payload:
        key = repo_ref.valkey_key("brain-item", str(entry.number))
        tmp_key = f"{key}:tmp"
        fields = {
            "schema": SCHEMA,
            "verdict": entry.verdict.value,
            "tool_id": entry.tool_id,
            "refs": " ".join(reference_key_id(u) for u in entry.refs),
            "checked_at": entry.checked_at.isoformat(),
            "state": entry.state.value,
        }
        rename_rebuild(tier, temp_key=tmp_key, target_key=key, fields=fields)
        audit_change(
            tier, repo_ref, task="repair", kind="item", entry_id=str(entry.number), changed_at=now
        )
        if monitor.record_tx():
            return False
    for tid, nums in sorted(tool_items.items()):
        url, name, checked = tool_meta[tid]
        tkey = repo_ref.valkey_key("brain-tool", tool_key_id(tid))
        fields = {
            "schema": SCHEMA,
            "id": tid,
            "url": url,
            "name": name,
            "checked_at": checked,
            "items": " ".join(map(str, nums)),
        }
        rename_rebuild(tier, temp_key=f"{tkey}:tmp", target_key=tkey, fields=fields)
        audit_change(
            tier, repo_ref, task="repair", kind="tool", entry_id=tool_key_id(tid), changed_at=now
        )
        if monitor.record_tx():
            return False
    for url, nums in sorted(ref_items.items()):
        _, checked = ref_meta[url]
        rkey = repo_ref.valkey_key("brain-ref", reference_key_id(url))
        fields = {
            "schema": SCHEMA,
            "url": url,
            "checked_at": checked,
            "items": " ".join(map(str, nums)),
        }
        rename_rebuild(tier, temp_key=f"{rkey}:tmp", target_key=rkey, fields=fields)
        audit_change(
            tier,
            repo_ref,
            task="repair",
            kind="ref",
            entry_id=reference_key_id(url),
            changed_at=now,
        )
        if monitor.record_tx():
            return False
    return True


def _delete_off_repo_keys(tier: Any, off_repos: Sequence[str], now: datetime) -> int:
    """Remove `brain-item`, `brain-tool`, and `brain-ref` keys for off repositories."""
    if tier is None or not off_repos:
        return 0
    removed = 0
    for repo in off_repos:
        ref = RepoRef(repo)
        for kind in ("brain-item", "brain-tool", "brain-ref"):
            keys = scan_keys(tier, f"{ref.valkey_key(kind)}:*")
            if keys:
                removed += int(tier.unlink(*keys) or 0)
        audit_change(tier, ref, task="repair", kind="off_repo", entry_id=ref.key, changed_at=now)
    count_removed_keys("off_repo", removed)
    return removed


def _delete_stale_keys(tier: Any, repo_ref: RepoRef, *, max_delete: int, now: datetime) -> int:
    """Delete up to `max_delete` orphan or old-kind keys, then apply the lifecycle expiry to the
    durable entries of `repo_ref` (#9691): an entry stale for 60 days becomes `retired`, and an
    entry retired for 30 days is deleted. The expiry skips decision entries. The result counts the
    keys and the entries that were deleted."""
    if tier is None or max_delete <= 0:
        return 0
    candidates: list[str] = []
    for prefix in ("brain-orphan", "brain-old"):
        candidates.extend(scan_keys(tier, f"{repo_ref.valkey_key(prefix)}:*"))
    batch = candidates[:max_delete]
    deleted = int(tier.unlink(*batch) or 0) if batch else 0
    expired = expire_entries(tier.client, repo_ref.key, now, max_changes=max_delete - deleted)
    count_removed_keys("orphan", deleted + expired.deleted)
    return deleted + expired.deleted


def _repair_devops_ttls(devops_tier: Any) -> int:
    """Ensure every `valkey-devops` brain key has a positive TTL."""
    if devops_tier is None:
        return 0
    fixed = 0
    for key in scan_keys(devops_tier, f"{CONST_VALKEY_ROADMAP_PREFIX}:*"):
        ttl = key_ttl(devops_tier, key)
        if ttl == -1 and devops_tier.expire(key, CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS):
            fixed += 1
    return fixed


def _check_reference_links(
    tier: Any,
    repo_ref: RepoRef,
    link_status_fn: Callable[[str], int] | None,
    max_links: int,
    now: datetime,
) -> int:
    """Check up to `max_links` reference URLs; mark `dead="true"` after 2 consecutive 404s."""
    if tier is None or link_status_fn is None:
        return 0
    ref_keys = scan_keys(tier, f"{repo_ref.valkey_key('brain-ref')}:*")[:max_links]
    marked_dead = 0
    for key in ref_keys:
        raw_url = tier.hget(key, "url")
        if not raw_url:
            continue
        url = raw_url.decode("utf-8", "replace")
        status = link_status_fn(url)
        raw_misses = tier.hget(key, "not_found_runs")
        misses = int(raw_misses.decode("utf-8", "replace")) if raw_misses else 0
        if status == 404:
            misses += 1
            dead = "true" if misses >= 2 else "false"
            if dead == "true":
                marked_dead += 1
            tier.hset(
                key, {"not_found_runs": str(misses), "dead": dead, "checked_at": now.isoformat()}
            )
        elif misses > 0:
            tier.hset(key, {"not_found_runs": "0", "dead": "false", "checked_at": now.isoformat()})
    return marked_dead


def run_repair(
    repo: str,
    *,
    mode: RowMode | None = None,
    tier: Any = None,
    devops_tier: Any = None,
    off_repos: Sequence[str] = (),
    blocks: Sequence[Item] = (),
    link_status_fn: Callable[[str], int] | None = None,
    sigterm_after_tx: list[int] | None = None,
    now: datetime | None = None,
) -> BrainRunResult:
    """Run project brain repair with bounded deletions and safe stop."""
    active_mode = _resolve_mode(mode)
    moment = now or datetime.now(UTC)
    repo_ref = RepoRef(repo)
    try:
        assert_tier_reachable(tier)
        assert_tier_reachable(devops_tier)
    except ValkeyError:
        record_task_metrics("repair", "tempfail", now=moment)
        return BrainRunResult(
            task="repair", mode=active_mode, result="tempfail", exit_code=CONST_EXIT_TEMPFAIL
        )

    if active_mode in ("off", "plan"):
        res_name = "ok" if active_mode == "plan" else "off"
        record_task_metrics("repair", res_name, now=moment)
        return BrainRunResult(task="repair", mode=active_mode, result=res_name)

    with StopMonitor(sigterm_after_tx) as monitor:
        deleted_off = _delete_off_repo_keys(tier, off_repos, moment)
        continued = _rebuild_from_blocks(tier, repo_ref, blocks, monitor, moment)
        if not continued or monitor.stopped:
            write_run_record(
                tier, repo_ref, task="repair", result="stopped", mode=active_mode, now=moment
            )
            record_task_metrics("repair", "stopped", now=moment)
            return BrainRunResult(
                task="repair",
                mode=active_mode,
                result="stopped",
                exit_code=0,
                deleted_off_repo=deleted_off,
            )
        _check_reference_links(
            tier, repo_ref, link_status_fn, DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_LINKS, moment
        )
        deleted_orphans = _delete_stale_keys(
            tier, repo_ref, max_delete=DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_DELETE, now=moment
        )
        _repair_devops_ttls(devops_tier)
        deleted_orphans += _repair_owner_entries(tier, moment)

    write_run_record(tier, repo_ref, task="repair", result="ok", mode=active_mode, now=moment)
    record_task_metrics("repair", "ok", now=moment)
    return BrainRunResult(
        task="repair",
        mode=active_mode,
        result="ok",
        deleted_off_repo=deleted_off,
        deleted_orphans=deleted_orphans,
    )


def _repair_owner_entries(tier: Any, now: datetime) -> int:
    """Write the canary of the owner scope and apply the lifecycle expiry to its entries (#9691).
    The result counts the entries that were deleted. A restore test reads the canary."""
    if tier is None:
        return 0
    write_canary(tier.client, now)
    expired = expire_entries(
        tier.client, OWNER_SCOPE, now, max_changes=DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_DELETE
    )
    count_removed_keys("orphan", expired.deleted)
    return expired.deleted


def _merge_refs_by_repo_path(refs: Sequence[Mapping[str, Any]]) -> tuple[int, list[str]]:
    """Merge reference entries sharing one `(repo, path)` pair and return count + merged ids."""
    seen: dict[tuple[str, str], Mapping[str, Any]] = {}
    merged_ids: list[str] = []
    for entry in refs:
        key = (str(entry.get("repo", "")).lower(), str(entry.get("path", "")))
        if not key[0] or not key[1]:
            continue
        if key in seen:
            merged_ids.append(str(entry.get("key", f"{key[0]}:{key[1]}")))
        else:
            seen[key] = entry
    return len(merged_ids), merged_ids


def _merge_insights_by_jaccard(insights: Sequence[Mapping[str, Any]]) -> tuple[int, list[str]]:
    """Report the entries whose link sets share Jaccard similarity >= 0.5 with an earlier group.

    Only an active entry that is not a decision joins a group: a retired, stale or superseded
    entry has ended, and no brain run merges a decision entry (#9691). The function reads the
    validity fields and writes nothing. The curator proposes the merge, and the writer function
    applies it.
    """
    groups: list[set[str]] = []
    merged_ids: list[str] = []
    for entry in insights:
        if entry.get("kind") == "decision" or entry.get("state", "active") != "active":
            continue
        members = {str(link) for link in entry.get("links", ())}
        matched = False
        for existing in groups:
            union = existing | members
            if union and (len(existing & members) / len(union)) >= 0.5:
                existing.update(members)
                merged_ids.append(str(entry.get("key", "insight")))
                matched = True
                break
        if not matched:
            groups.append(set(members))
    return len(merged_ids), merged_ids


def run_consolidate(
    repo: str,
    *,
    store: RoadmapStore | None,
    edges: Edges | None,
    mode: RowMode | None = None,
    tier: Any = None,
    refs: Sequence[Mapping[str, Any]] = (),
    insights: Sequence[Mapping[str, Any]] = (),
    spent_usd: float = 0.0,
    call_cost_usd: float = DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD,
    daily_cap_usd: float | None = None,
    now: datetime | None = None,
) -> BrainRunResult:
    """Judge the shortlists of the consolidate job and apply deterministic rule merges.

    The step runs the job of `devops roadmap consolidate` (#6596), so one rule holds the shortlist
    builder, the judge, the call limit and the judgement store of `valkey-roadmap`.
    """
    active_mode = _resolve_mode(mode)
    moment = now or datetime.now(UTC)
    repo_ref = RepoRef(repo)
    cap = min(
        daily_cap_usd if daily_cap_usd is not None else load_settings().roadmap.brain.daily_cap_usd,
        DEFAULT_ROADMAP_BRAIN_DAILY_CAP_USD,
    )
    try:
        assert_tier_reachable(tier)
    except ValkeyError:
        record_task_metrics("consolidate", "tempfail", now=moment)
        return BrainRunResult(
            task="consolidate", mode=active_mode, result="tempfail", exit_code=CONST_EXIT_TEMPFAIL
        )

    if active_mode in ("off", "plan"):
        res_name = "ok" if active_mode == "plan" else "off"
        record_task_metrics("consolidate", res_name, now=moment)
        return BrainRunResult(task="consolidate", mode=active_mode, result=res_name)

    if store is None or edges is None:
        raise ValidationError(MESSAGES.roadmap.brain_consolidate_needs_store, field="store")

    merged_r, r_ids = _merge_refs_by_repo_path(refs)
    merged_i, i_ids = _merge_insights_by_jaccard(insights)

    changed = 0
    for kind, eid in [
        *(("ref", k) for k in r_ids),
        *(("insight", k) for k in i_ids),
    ]:
        if changed >= DEFAULT_ROADMAP_BRAIN_CONSOLIDATE_MAX_CHANGES:
            break
        audit_change(tier, repo_ref, task="consolidate", kind=kind, entry_id=eid, changed_at=moment)
        changed += 1

    plan = consolidate_job.run_consolidate(
        store,
        edges,
        repo=repo,
        directory=_data_dir(),
        today=moment.date(),
        tier=tier,
        cap_usd=max(0.0, cap - spent_usd),
        call_cost_usd=call_cost_usd,
    )
    partial = plan.spend_exceeded or plan.budget_exceeded
    res_status = "partial" if partial else "ok"
    write_run_record(
        tier,
        repo_ref,
        task="consolidate",
        result=res_status,
        mode=active_mode,
        unjudged=plan.unjudged,
        now=moment,
    )
    record_task_metrics("consolidate", res_status, now=moment)
    return BrainRunResult(
        task="consolidate",
        mode=active_mode,
        result=res_status,
        merged_refs=merged_r,
        merged_insights=merged_i,
        changed_entries=changed,
        remaining_shortlists=plan.unjudged,
    )


def _entry_score(entry: Mapping[str, Any]) -> float:
    """Compute deterministic quality score from freshness, source state, use, and support."""
    age_days = max(0, int(entry.get("age_days", 0)))
    freshness = max(0.0, 2.0 - (age_days / 30.0))
    source_score = 1.0 if entry.get("source_open", True) else 0.0
    use_score = min(2.0, float(entry.get("uses", 0)) * 0.5)
    support_score = min(2.0, float(entry.get("support", 0)) * 0.5)
    return freshness + source_score + use_score + support_score


def run_evaluate(
    repo: str,
    *,
    mode: RowMode | None = None,
    tier: Any = None,
    entries: Sequence[dict[str, Any]] = (),
    now: datetime | None = None,
) -> BrainRunResult:
    """Score up to 300 entries deterministically (0 generative calls)."""
    active_mode = _resolve_mode(mode)
    moment = now or datetime.now(UTC)
    repo_ref = RepoRef(repo)
    try:
        assert_tier_reachable(tier)
    except ValkeyError:
        record_task_metrics("evaluate", "tempfail", now=moment)
        return BrainRunResult(
            task="evaluate", mode=active_mode, result="tempfail", exit_code=CONST_EXIT_TEMPFAIL
        )

    if active_mode in ("off", "plan"):
        res_name = "ok" if active_mode == "plan" else "off"
        record_task_metrics("evaluate", res_name, now=moment)
        return BrainRunResult(task="evaluate", mode=active_mode, result=res_name)

    scored = 0
    changed = 0
    for entry in entries[:DEFAULT_ROADMAP_BRAIN_EVALUATE_MAX_ENTRIES]:
        score = _entry_score(entry)
        if score < 1.0:
            entry["status"] = "stale"
            changed += 1
        elif score < _STALE_SCORE_THRESHOLD:
            entry["status"] = "weak"
            changed += 1
        scored += 1

    write_run_record(tier, repo_ref, task="evaluate", result="ok", mode=active_mode, now=moment)
    record_task_metrics("evaluate", "ok", now=moment)
    return BrainRunResult(
        task="evaluate",
        mode=active_mode,
        result="ok",
        changed_entries=changed,
        scored_entries=scored,
    )


def run_daily(
    repo: str,
    *,
    mode: RowMode | None = None,
    tier: Any = None,
    devops_tier: Any = None,
    consolidate_store: RoadmapStore | None = None,
    edges: Edges | None = None,
    repair_fn: Callable[..., Any] | None = None,
    consolidate_fn: Callable[..., Any] | None = None,
    evaluate_fn: Callable[..., Any] | None = None,
    now: datetime | None = None,
) -> BrainRunResult:
    """Run repair, consolidate, and evaluate in order without calling `due_jobs`.

    `consolidate_store` and `edges` are the store and the edges of the consolidate step, which the
    command builds in mode `on` (#6596).
    """
    active_mode = _resolve_mode(mode)
    moment = now or datetime.now(UTC)
    repo_ref = RepoRef(repo)
    try:
        assert_tier_reachable(tier)
        assert_tier_reachable(devops_tier)
    except ValkeyError:
        record_task_metrics("daily", "tempfail", now=moment)
        return BrainRunResult(
            task="daily", mode=active_mode, result="tempfail", exit_code=CONST_EXIT_TEMPFAIL
        )

    if active_mode in ("off", "plan"):
        res_name = "ok" if active_mode == "plan" else "off"
        record_task_metrics("daily", res_name, now=moment)
        return BrainRunResult(task="daily", mode=active_mode, result=res_name)

    steps: tuple[tuple[str, Callable[[], Any]], ...] = (
        (
            "repair",
            (
                lambda: repair_fn(
                    repo,
                    mode=active_mode,
                    tier=tier,
                    devops_tier=devops_tier,
                    now=moment,
                )
            )
            if repair_fn
            else (
                lambda: run_repair(
                    repo,
                    mode=active_mode,
                    tier=tier,
                    devops_tier=devops_tier,
                    now=moment,
                )
            ),
        ),
        (
            "consolidate",
            (
                lambda: consolidate_fn(
                    repo,
                    mode=active_mode,
                    tier=tier,
                    store=consolidate_store,
                    edges=edges,
                    now=moment,
                )
            )
            if consolidate_fn
            else (
                lambda: run_consolidate(
                    repo,
                    mode=active_mode,
                    tier=tier,
                    store=consolidate_store,
                    edges=edges,
                    now=moment,
                )
            ),
        ),
        (
            "evaluate",
            (lambda: evaluate_fn(repo, mode=active_mode, tier=tier, now=moment))
            if evaluate_fn
            else (lambda: run_evaluate(repo, mode=active_mode, tier=tier, now=moment)),
        ),
    )
    outcomes: list[str] = []
    overall = "ok"
    for name, fn in steps:
        out = fn()
        status = out.result if isinstance(out, BrainRunResult) else str(out.get("result", "ok"))
        exit_code = (
            out.exit_code if isinstance(out, BrainRunResult) else int(out.get("exit_code", 0))
        )
        outcomes.append(f"{name}:{status}")
        if exit_code == CONST_EXIT_TEMPFAIL:
            record_task_metrics("daily", "tempfail", now=moment)
            return BrainRunResult(
                task="daily",
                mode=active_mode,
                result="tempfail",
                exit_code=CONST_EXIT_TEMPFAIL,
                step_results=tuple(outcomes),
            )
        if status in ("stopped", "partial"):
            overall = status
            if status == "stopped":
                break

    write_run_record(tier, repo_ref, task="daily", result=overall, mode=active_mode, now=moment)
    record_task_metrics("daily", overall, now=moment)
    return BrainRunResult(
        task="daily", mode=active_mode, result=overall, step_results=tuple(outcomes)
    )


__all__ = [
    "open_brain_tiers",
    "run_consolidate",
    "run_daily",
    "run_evaluate",
    "run_repair",
]
