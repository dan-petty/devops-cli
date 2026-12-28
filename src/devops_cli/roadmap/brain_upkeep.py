"""Daily project brain upkeep tasks: repair, proposals, consolidate, evaluate, and daily (#4687,
#9640).

Mode `plan` runs every step and records `planned`; it writes planned proposal fields with
`HSETEX ... KEEPTTL`, derived data (the index and the job digests) and the run records, and judges
no shortlist. Mode `on` accepts or refuses each pending proposal and writes its durable entry. The
review of the entries (`brain_review`) runs after these tasks, once for all scopes."""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from devops_cli.config.constants import (
    CONST_EXIT_TEMPFAIL,
    CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS,
    CONST_VALKEY_ROADMAP_PREFIX,
)
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_BRAIN_CONSOLIDATE_MAX_CHANGES,
    DEFAULT_ROADMAP_BRAIN_CONSOLIDATE_PAIR_CASES,
    DEFAULT_ROADMAP_BRAIN_DAILY_CAP_USD,
    DEFAULT_ROADMAP_BRAIN_EVALUATE_MAX_ENTRIES,
    DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_DELETE,
    DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_LINKS,
    DEFAULT_ROADMAP_CONSOLIDATE_CALL_COST_USD,
    RowMode,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions.ai import ModelGatewayUnreachableError
from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.lang import MESSAGES
from devops_cli.roadmap import brain_proposals, brain_review, brain_store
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
from devops_cli.roadmap.brain_jobdigest import write_job_digest
from devops_cli.roadmap.brain_store import OWNER_SCOPE, expire_entries, write_canary
from devops_cli.roadmap.consolidate import Edges
from devops_cli.roadmap.job_result import BrainDailyResult, RoadmapJob, log_job_result
from devops_cli.roadmap.stores.store import IssueRecord, Item, RoadmapStore
from devops_cli.telemetry.instruments import BRAIN_PROPOSALS_TOTAL, emit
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

    if active_mode == "off":
        record_task_metrics("repair", "off", now=moment)
        return BrainRunResult(task="repair", mode=active_mode, result="off")

    res_name = "planned" if active_mode == "plan" else "ok"
    with StopMonitor(sigterm_after_tx) as monitor:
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
            )
        _check_reference_links(
            tier, repo_ref, link_status_fn, DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_LINKS, moment
        )
        deleted_orphans = _delete_stale_keys(
            tier, repo_ref, max_delete=DEFAULT_ROADMAP_BRAIN_REPAIR_MAX_DELETE, now=moment
        )
        _repair_devops_ttls(devops_tier)
        deleted_orphans += _repair_owner_entries(tier, moment)
        _repair_job_digest(tier, repo_ref, moment)

    write_run_record(tier, repo_ref, task="repair", result=res_name, mode=active_mode, now=moment)
    record_task_metrics("repair", res_name, now=moment)
    return BrainRunResult(
        task="repair",
        mode=active_mode,
        result=res_name,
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


def _repair_job_digest(tier: Any, repo_ref: RepoRef, now: datetime) -> None:
    """Write the digest that the jobs of `repo_ref` read (#11724). It is derived data, so each mode
    but `off` writes it."""
    if tier is None:
        return
    scopes = (repo_ref.key, OWNER_SCOPE)
    active = {scope: _active_entries(scope, tier.client) for scope in scopes}
    write_job_digest(tier.client, repo_ref, active, now)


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


@dataclass(frozen=True)
class EntryPair:
    """Two active brain entries that the consolidate review compares, and their similarity."""

    a: str
    b: str
    similarity: float


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right):
        return 0.0
    norm_left = math.sqrt(math.sumprod(left, left))
    norm_right = math.sqrt(math.sumprod(right, right))
    if norm_left == 0.0 or norm_right == 0.0:
        return 0.0
    return math.sumprod(left, right) / (norm_left * norm_right)


def _active_entries(scope: str, client: Any = None) -> dict[str, dict[str, Any]]:
    """The active entries of `scope` from the `brain-entries` hash at run time."""
    return _active(brain_store.entries_of(scope, client=client))


def _active(entries: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """The entries of `entries` that are active and of a schema that this release reads."""
    active: dict[str, dict[str, Any]] = {}
    for name, record in entries.items():
        if name.startswith("_") or record.get("state", "active") != "active":
            continue
        schema = record.get("schema")
        if isinstance(schema, int) and schema > brain_store.SCHEMA:
            continue
        active[name] = dict(record)
    return active


def _nearest_pairs(
    entries: Mapping[str, Mapping[str, Any]],
    embed: Callable[[Sequence[str]], Sequence[Sequence[float]]],
    limit: int,
) -> tuple[EntryPair, ...]:
    """The `limit` nearest unlabelled pairs of `entries` by cosine similarity."""
    names = sorted(entries)
    if len(names) < 2:
        return ()
    texts = [f"{entries[name].get('title', '')}\n{entries[name].get('body', '')}" for name in names]
    vectors = {name: list(vector) for name, vector in zip(names, embed(texts), strict=True)}
    pairs = [
        EntryPair(a, b, _cosine(vectors[a], vectors[b]))
        for index, a in enumerate(names)
        for b in names[index + 1 :]
        if not brain_review.names_each_other(entries, a, b)
    ]
    pairs.sort(key=lambda pair: (-pair.similarity, pair.a, pair.b))
    return tuple(pairs[:limit])


def entry_pairs(
    scope: str,
    embed: Callable[[Sequence[str]], Sequence[Sequence[float]]],
    *,
    mode: RowMode,
    now: datetime,
    active: Mapping[str, Mapping[str, Any]] | None = None,
) -> tuple[EntryPair, ...]:
    """The 5 nearest unlabelled pairs of `scope` for the review. `active` holds the active entries
    when the caller has read them. Mode `plan` reads also the entries that the accept step would
    write. A store or an embedding model that does not answer is a soft miss: one warning and no
    pair."""
    try:
        if mode == "plan":
            active = _active(brain_proposals.planned_entries(scope, now))
        elif active is None:
            active = _active_entries(scope)
        ready = {
            name: record for name, record in active.items() if brain_review.can_pair(record, mode)
        }
        return _nearest_pairs(ready, embed, DEFAULT_ROADMAP_BRAIN_CONSOLIDATE_PAIR_CASES)
    except (BrainStoreError, ModelGatewayUnreachableError) as exc:
        logger.warning("brain consolidate: no pair for scope %s: %s", scope, exc)
        return ()


def _log_entry_pairs(pairs: Sequence[EntryPair]) -> None:
    """The default review seam: it logs the pair ids and writes no verdict."""
    for pair in pairs:
        logger.info(json.dumps({"event": "brain_review_pair", "a": pair.a, "b": pair.b}))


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
    review_fn: Callable[[Sequence[EntryPair]], Any] | None = None,
    now: datetime | None = None,
) -> BrainRunResult:
    """Judge the shortlists of the consolidate job and apply deterministic rule merges.

    The step runs the job of `devops roadmap consolidate` (#6596), so one rule holds the shortlist
    builder, the judge, the call limit and the judgement store of `valkey-roadmap`. It reads the
    `brain-entries` hash at run time, embeds each entry that the review can pair, sends the 5
    nearest unlabelled pairs to `review_fn` (the default logs the pair ids) and writes no relation
    label (#9640). Mode `plan` judges no shortlist.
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

    if active_mode == "off":
        record_task_metrics("consolidate", "off", now=moment)
        return BrainRunResult(task="consolidate", mode=active_mode, result="off")

    try:
        active = _active_entries(repo, getattr(tier, "client", None))
    except BrainStoreError, ValkeyError:
        record_task_metrics("consolidate", "tempfail", now=moment)
        return BrainRunResult(
            task="consolidate", mode=active_mode, result="tempfail", exit_code=CONST_EXIT_TEMPFAIL
        )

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

    cases = 0
    if edges is not None:
        pairs = entry_pairs(repo, edges.embed, mode=active_mode, now=moment, active=active)
        if pairs:
            (review_fn or _log_entry_pairs)(pairs)
        cases = len(pairs)

    if active_mode == "plan":
        write_run_record(
            tier,
            repo_ref,
            task="consolidate",
            result="planned",
            mode=active_mode,
            unjudged=len(active),
            now=moment,
        )
        record_task_metrics("consolidate", "planned", now=moment)
        return BrainRunResult(
            task="consolidate",
            mode=active_mode,
            result="planned",
            merged_refs=merged_r,
            merged_insights=merged_i,
            changed_entries=changed,
            cases_recorded=cases,
        )

    if store is None or edges is None:
        raise ValidationError(MESSAGES.roadmap.brain_consolidate_needs_store, field="store")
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
        cases_recorded=cases,
    )


def _entry_score(entry: Mapping[str, Any]) -> float:
    """Compute deterministic quality score from freshness, source state, use, and support."""
    age_days = max(0, int(entry.get("age_days", 0)))
    freshness = max(0.0, 2.0 - (age_days / 30.0))
    source_score = 1.0 if entry.get("source_open", True) else 0.0
    use_score = min(2.0, float(entry.get("uses", 0)) * 0.5)
    support_score = min(2.0, float(entry.get("support", 0)) * 0.5)
    return freshness + source_score + use_score + support_score


def _score_record(record: Mapping[str, Any], moment: datetime) -> float:
    """Score one durable entry record from its stored fields, or from its timestamps and links."""
    scored = dict(record)
    if "age_days" not in scored:
        stamp = record.get("updated_at") or record.get("created_at")
        if isinstance(stamp, str):
            try:
                age = moment - datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                scored["age_days"] = max(0, int(age.total_seconds() // 86400))
            except ValueError:
                scored["age_days"] = 0
    if "support" not in scored and isinstance(record.get("links"), (list, tuple)):
        scored["support"] = len(record["links"])
    return _entry_score(scored)


def run_evaluate(
    repo: str,
    *,
    mode: RowMode | None = None,
    tier: Any = None,
    now: datetime | None = None,
) -> BrainRunResult:
    """Score up to 300 active entries at run time, deterministically (0 generative calls).

    It reads the `brain-entries` hash, logs its stale and weak verdicts, and writes no status
    field (#9640)."""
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

    if active_mode == "off":
        record_task_metrics("evaluate", "off", now=moment)
        return BrainRunResult(task="evaluate", mode=active_mode, result="off")

    try:
        active = _active_entries(repo, getattr(tier, "client", None))
    except BrainStoreError, ValkeyError:
        record_task_metrics("evaluate", "tempfail", now=moment)
        return BrainRunResult(
            task="evaluate", mode=active_mode, result="tempfail", exit_code=CONST_EXIT_TEMPFAIL
        )

    scored = 0
    changed = 0
    for name in sorted(active)[:DEFAULT_ROADMAP_BRAIN_EVALUATE_MAX_ENTRIES]:
        score = _score_record(active[name], moment)
        verdict: str | None = None
        if score < 1.0:
            verdict = "stale"
        elif score < _STALE_SCORE_THRESHOLD:
            verdict = "weak"
        if verdict is not None:
            logger.info(json.dumps({"event": "brain_evaluate", "id": name, "verdict": verdict}))
            changed += 1
        scored += 1

    res_name = "planned" if active_mode == "plan" else "ok"
    write_run_record(tier, repo_ref, task="evaluate", result=res_name, mode=active_mode, now=moment)
    record_task_metrics("evaluate", res_name, now=moment)
    return BrainRunResult(
        task="evaluate",
        mode=active_mode,
        result=res_name,
        changed_entries=changed,
        scored_entries=scored,
    )


def _write_planned(
    client: Any,
    planned: Sequence[brain_proposals.PlannedProposal],
    moment: datetime,
) -> None:
    """Write the planned fields of each changed proposal with `HSETEX ... KEEPTTL`."""
    commands: list[list[Any]] = []
    for item in planned:
        record = dict(item.proposal.record)
        same_rev = record.get("planned_rev") == item.proposal.rev
        same_support = record.get("planned_support") == item.support
        if record.get("planned_rev") is not None and same_rev and same_support:
            continue
        record.update(item.fields(moment))
        key = brain_store.pending_key(item.proposal.origin, item.proposal.scope)
        commands.append(
            [
                "HSETEX",
                key,
                "KEEPTTL",
                "FIELDS",
                1,
                item.proposal.id,
                json.dumps(record, sort_keys=True),
            ]
        )
    if not commands:
        return
    try:
        client.pipeline(commands)
    except ValkeyError as exc:
        raise BrainStoreError(f"The brain store failed HSETEX: {type(exc).__name__}") from exc


def run_proposals(
    scope: str,
    *,
    mode: RowMode | None = None,
    tier: Any = None,
    now: datetime | None = None,
    client: Any = None,
) -> BrainRunResult:
    """Decide (mode `on`) or plan (mode `plan`) each pending proposal of `scope` (#9640).

    Mode `on` calls `brain_proposals.accept_proposals` once. Mode `plan` writes `planned_at`,
    `planned_verdict`, `planned_support` and `planned_rev` into each proposal record with
    `HSETEX ... KEEPTTL` when its rev or its support changed, and writes no entry. A store that
    does not answer during the step is a soft miss: one warning, no decision, result `tempfail`
    and exit 0, so the pending proposal waits for the next run."""
    active_mode = _resolve_mode(mode)
    moment = now or datetime.now(UTC)
    if active_mode == "off":
        record_task_metrics("proposals", "off", now=moment)
        return BrainRunResult(task="proposals", mode=active_mode, result="off")

    try:
        assert_tier_reachable(tier)
        if active_mode == "plan":
            planned = brain_proposals.plan_proposals(scope, moment)
            connection = client or brain_store.store_client()
            _write_planned(connection, planned, moment)
            for item in planned:
                emit(BRAIN_PROPOSALS_TOTAL, 1, {"outcome": item.outcome})
            record_task_metrics("proposals", "planned", now=moment)
            accepted = sum(1 for item in planned if item.verdict == "accept")
            return BrainRunResult(
                task="proposals",
                mode=active_mode,
                result="planned",
                proposals_accepted=accepted,
                proposals_refused=len(planned) - accepted,
            )
        decisions = brain_proposals.accept_proposals(scope, moment)
        record_task_metrics("proposals", "ok", now=moment)
        accepted = sum(
            1 for decision in decisions if decision.state is brain_proposals.ProposalState.ACCEPTED
        )
        return BrainRunResult(
            task="proposals",
            mode=active_mode,
            result="ok",
            proposals_accepted=accepted,
            proposals_refused=len(decisions) - accepted,
        )
    except (BrainStoreError, ValkeyError) as exc:
        logger.warning(
            "brain proposals: the store does not answer for scope %s: %s",
            scope,
            type(exc).__name__,
        )
        record_task_metrics("proposals", "tempfail", now=moment)
        return BrainRunResult(task="proposals", mode=active_mode, result="tempfail", exit_code=0)


def _out_field(out: Any, name: str, default: Any = 0) -> Any:
    if isinstance(out, Mapping):
        return out.get(name, default)
    return getattr(out, name, default)


def _add_step_counts(counts: dict[str, int], out: Any) -> None:
    """Add the work counts of one step to the counts of the daily result line."""
    counts["proposals_accepted"] += int(_out_field(out, "proposals_accepted", 0) or 0)
    counts["proposals_refused"] += int(_out_field(out, "proposals_refused", 0) or 0)
    counts["entries_scored"] += int(
        _out_field(out, "scored_entries", _out_field(out, "entries_scored", 0)) or 0
    )
    counts["cases_recorded"] += int(_out_field(out, "cases_recorded", 0) or 0)


def run_daily(
    repo: str,
    *,
    mode: RowMode | None = None,
    tier: Any = None,
    devops_tier: Any = None,
    consolidate_store: RoadmapStore | None = None,
    edges: Edges | None = None,
    repair_fn: Callable[..., Any] | None = None,
    proposals_fn: Callable[..., Any] | None = None,
    consolidate_fn: Callable[..., Any] | None = None,
    evaluate_fn: Callable[..., Any] | None = None,
    review_fn: Callable[[Sequence[EntryPair]], Any] | None = None,
    spent_usd: float = 0.0,
    now: datetime | None = None,
) -> BrainRunResult:
    """Run repair, proposals, consolidate, and evaluate in order without calling `due_jobs`.

    `consolidate_store` and `edges` are the store and the edges of the consolidate step, which the
    command builds (#6596). `review_fn` takes the pairs that this step picks for the review, and
    `spent_usd` is the spend of the daily run so far, which counts for the cap of the step. Each
    repository run writes one `brain_daily` result line in mode `plan` or `on`; mode `off` writes
    no line (#9640).
    """
    active_mode = _resolve_mode(mode)
    moment = now or datetime.now(UTC)
    repo_ref = RepoRef(repo)
    try:
        assert_tier_reachable(tier)
        assert_tier_reachable(devops_tier)
    except ValkeyError:
        record_task_metrics("daily", "tempfail", now=moment)
        if active_mode != "off":
            log_job_result(
                RoadmapJob.BRAIN_DAILY,
                repo,
                None,
                BrainDailyResult.FAILED.value,
                counts=_zero_counts(),
            )
        return BrainRunResult(
            task="daily", mode=active_mode, result="tempfail", exit_code=CONST_EXIT_TEMPFAIL
        )

    steps = _daily_steps(
        repo,
        active_mode=active_mode,
        tier=tier,
        devops_tier=devops_tier,
        consolidate_store=consolidate_store,
        edges=edges,
        repair_fn=repair_fn,
        proposals_fn=proposals_fn,
        consolidate_fn=consolidate_fn,
        evaluate_fn=evaluate_fn,
        review_fn=review_fn,
        spent_usd=spent_usd,
        moment=moment,
    )
    outcomes: list[str] = []
    counts = _zero_counts()
    overall = "planned" if active_mode == "plan" else "ok"
    for name, fn in steps:
        out = fn()
        status = out.result if isinstance(out, BrainRunResult) else str(out.get("result", "ok"))
        exit_code = (
            out.exit_code if isinstance(out, BrainRunResult) else int(out.get("exit_code", 0))
        )
        outcomes.append(f"{name}:{status}")
        _add_step_counts(counts, out)
        if exit_code != 0:
            return _daily_failed(repo, active_mode, moment, tuple(outcomes), counts, exit_code)
        if status in ("stopped", "partial"):
            overall = status
            if status == "stopped":
                break

    overall = _daily_overall(active_mode, overall)
    if active_mode != "off":
        outcome = BrainDailyResult.PLANNED if active_mode == "plan" else BrainDailyResult.APPLIED
        log_job_result(RoadmapJob.BRAIN_DAILY, repo, None, outcome.value, counts=counts)
    write_run_record(tier, repo_ref, task="daily", result=overall, mode=active_mode, now=moment)
    record_task_metrics("daily", overall, now=moment)
    return BrainRunResult(
        task="daily",
        mode=active_mode,
        result=overall,
        step_results=tuple(outcomes),
        proposals_accepted=counts["proposals_accepted"],
        proposals_refused=counts["proposals_refused"],
        scored_entries=counts["entries_scored"],
        cases_recorded=counts["cases_recorded"],
    )


def _daily_overall(active_mode: RowMode, overall: str) -> str:
    """The result of a daily run from the result of its steps."""
    if active_mode == "off":
        return "off"
    if active_mode == "plan":
        return "planned" if overall != "stopped" else "stopped"
    return overall


def _daily_failed(
    repo: str,
    active_mode: RowMode,
    moment: datetime,
    outcomes: tuple[str, ...],
    counts: dict[str, int],
    exit_code: int,
) -> BrainRunResult:
    """Write the failed result line of a daily run that a step ended with an error exit code."""
    if active_mode != "off":
        log_job_result(
            RoadmapJob.BRAIN_DAILY,
            repo,
            None,
            BrainDailyResult.FAILED.value,
            counts=counts,
        )
    result = "tempfail" if exit_code == CONST_EXIT_TEMPFAIL else "failed"
    record_task_metrics("daily", "tempfail", now=moment)
    return BrainRunResult(
        task="daily",
        mode=active_mode,
        result=result,
        exit_code=exit_code,
        step_results=outcomes,
        proposals_accepted=counts["proposals_accepted"],
        proposals_refused=counts["proposals_refused"],
        scored_entries=counts["entries_scored"],
        cases_recorded=counts["cases_recorded"],
    )


def _daily_steps(
    repo: str,
    *,
    active_mode: RowMode,
    tier: Any,
    devops_tier: Any,
    consolidate_store: RoadmapStore | None,
    edges: Edges | None,
    repair_fn: Callable[..., Any] | None,
    proposals_fn: Callable[..., Any] | None,
    consolidate_fn: Callable[..., Any] | None,
    evaluate_fn: Callable[..., Any] | None,
    review_fn: Callable[[Sequence[EntryPair]], Any] | None,
    spent_usd: float,
    moment: datetime,
) -> tuple[tuple[str, Callable[[], Any]], ...]:
    """The four steps of the daily run in order: repair, proposals, consolidate, evaluate."""
    repair_call = repair_fn or run_repair
    proposals_call = proposals_fn or run_proposals
    consolidate_call = consolidate_fn or run_consolidate
    evaluate_call = evaluate_fn or run_evaluate
    return (
        (
            "repair",
            lambda: repair_call(
                repo, mode=active_mode, tier=tier, devops_tier=devops_tier, now=moment
            ),
        ),
        (
            "proposals",
            lambda: proposals_call(repo, mode=active_mode, tier=tier, now=moment),
        ),
        (
            "consolidate",
            lambda: consolidate_call(
                repo,
                mode=active_mode,
                tier=tier,
                store=consolidate_store,
                edges=edges,
                review_fn=review_fn,
                spent_usd=spent_usd,
                now=moment,
            ),
        ),
        (
            "evaluate",
            lambda: evaluate_call(repo, mode=active_mode, tier=tier, now=moment),
        ),
    )


def _zero_counts() -> dict[str, int]:
    return {
        "proposals_accepted": 0,
        "proposals_refused": 0,
        "entries_scored": 0,
        "cases_recorded": 0,
    }


__all__ = [
    "EntryPair",
    "entry_pairs",
    "open_brain_tiers",
    "run_consolidate",
    "run_daily",
    "run_evaluate",
    "run_proposals",
    "run_repair",
]
