"""Split stalled roadmap items into smaller sub-issues via intake (#4819)."""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic import Field

from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_ROADMAP_SPLIT_COMMENT_MARKER,
    CONST_ROADMAP_SPLIT_MAX_ITEMS_PER_RUN,
    CONST_ROADMAP_SPLIT_MAX_RUN_COST_USD,
)
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.lang.en import MESSAGES
from devops_cli.roadmap.body_hash import hash_text
from devops_cli.roadmap.intake.intake import (
    IntakeDecision,
    IntakePlan,
    NewCandidate,
    Outcome,
    Subject,
    apply_intake,
)
from devops_cli.roadmap.resolve_measure import UsefulRow, measure_useful, start_useful_count
from devops_cli.roadmap.stores.store import (
    ClaimRecordKey,
    CommentJob,
    CommentKind,
    CommentTarget,
    ImplementRecordKey,
    Item,
    ItemField,
    JobComment,
    RoadmapStore,
    SplitRecordKey,
    StageRecordKey,
)
from devops_cli.roadmap.title_labels import requested_labels

if TYPE_CHECKING:
    from devops_cli.roadmap.run import FailureLedger

_TASK_PROMPT: Final[str] = "roadmap_split.md"
_MIN_PARTS_PER_ITEM: Final[int] = 2
_MAX_PARTS_PER_ITEM: Final[int] = 5
_MAX_PARTS_PER_DAY: Final[int] = 10
_MAX_CHANGES_PER_GROUP: Final[int] = 5
_MAX_TOKENS_PER_ITEM: Final[int] = 300_000
_SPLIT_WINDOW_DAYS: Final[int] = 7
_NEEDS_SPLIT_LABEL: Final[str] = "needs-split"
_TOO_LARGE_LABEL: Final[str] = "too-large"

_REQUIREMENT_RE: Final[re.Pattern[str]] = re.compile(
    r"^### Requirement:[ \t]*(.+?)[ \t]*$", re.MULTILINE
)

_NON_SIZE_CLASSES: Final[frozenset[str]] = frozenset(
    {
        "ci_infra",
        "provider",
        "refused_tool",
        "conflict",
        "open_dependency",
        "person_wait",
    }
)
_SIZE_STOP_REASONS: Final[frozenset[str]] = frozenset(
    {
        "limit_reached",
        "timeout",
        "plan_defect",
        "no_change_in_fix",
        "refused_plan",
    }
)


class SplitPart(StructuredReply):
    """One proposed child issue produced by splitting a stalled roadmap item."""

    title: str
    body: str
    criteria_ids: tuple[str, ...]
    task_groups: tuple[tuple[str, ...], ...] = ()
    depends_on_parts: tuple[int, ...] = ()


class SplitPlan(StructuredReply):
    """Structured split proposal returned by the split model."""

    parts: tuple[SplitPart, ...] = Field(default_factory=tuple)


@dataclass(frozen=True)
class SplitEntry:
    """Outcome for a single roadmap item examined by a split run."""

    number: int
    action: str
    reason: str = ""
    parts: tuple[SplitPart, ...] = ()
    filed_numbers: tuple[int, ...] = ()


@dataclass(frozen=True)
class SplitResult:
    """Aggregate outcome of one `devops roadmap split` run."""

    repo: str
    entries: tuple[SplitEntry, ...] = ()
    dry_run: bool = False
    stopped_reason: str | None = None
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()
    tokens: int = 0
    cost_usd: float = 0.0


@dataclass
class _Budget:
    tokens_by_item: dict[int, int] = field(default_factory=dict)
    cost_usd: float = 0.0
    filed_today: int = 0


def _extract_criteria(body: str) -> tuple[str, ...]:
    return tuple(found.group(1).strip() for found in _REQUIREMENT_RE.finditer(body))


def _plan_defect_count(item: Item) -> int:
    raw = item.job_record.get(StageRecordKey.PLAN_DEFECTS)
    if raw is None:
        return 0
    try:
        return int(raw)
    except ValueError:
        return 0


def _stall_signature(item: Item) -> str:
    keys = (
        StageRecordKey.FAILED_CLASS,
        StageRecordKey.PLAN_DEFECTS,
        StageRecordKey.TEXT_HASH,
        StageRecordKey.NEEDS_SPLIT,
        ImplementRecordKey.STOPPED,
        ImplementRecordKey.REPAIR_ROUNDS,
    )
    parts = [item.title, item.body, *(str(item.job_record.get(key) or "") for key in keys)]
    return hash_text("\0".join(parts))


def split_input_hash(item: Item) -> str:
    """Stable digest of the inputs read when splitting `item`."""
    criteria = "\0".join(_extract_criteria(item.body))
    labels = "\0".join(sorted(item.labels))
    return hash_text("\0".join((_stall_signature(item), criteria, labels)))


def _is_claimed(item: Item) -> bool:
    return (
        bool(item.owner)
        or bool(item.job_record.get(ClaimRecordKey.REPLACED_STATUS))
        or any(lb == "claimed" or lb.startswith("owner/") for lb in item.labels)
    )


def _is_declined(item: Item) -> bool:
    declined = item.job_record.get(SplitRecordKey.DECLINED)
    if not declined:
        return False
    return declined == "*" or declined == _stall_signature(item)


def _is_excluded(item: Item) -> bool:
    return (
        item.is_tracker
        or item.is_task
        or item.status in ("Started", "In Progress")
        or _is_claimed(item)
        or _is_declined(item)
    )


def _non_size_cause(item: Item) -> str | None:
    for raw in (
        item.job_record.get(StageRecordKey.FAILED_CLASS),
        item.job_record.get(ImplementRecordKey.STOPPED),
    ):
        if raw in _NON_SIZE_CLASSES:
            return raw
    return None


def _has_size_cause(
    item: Item,
    *,
    failures: FailureLedger | None = None,
    repo: str = "",
) -> str | None:
    if (
        _TOO_LARGE_LABEL in item.labels
        or item.job_record.get(StageRecordKey.FAILED_CLASS) == "too-large"
    ):
        return "too-large"
    stopped = item.job_record.get(ImplementRecordKey.STOPPED)
    if stopped in _SIZE_STOP_REASONS:
        return stopped
    if _plan_defect_count(item) >= 2 and item.job_record.get(StageRecordKey.TEXT_HASH):
        return f"plan_defect:{_plan_defect_count(item)}"
    if (
        item.job_record.get(StageRecordKey.FAILED_CLASS) == "refused_plan"
        or stopped == "refused_plan"
    ):
        return "refused_plan"
    if (
        failures is not None
        and repo
        and failures.suspended(repo, "implement", str(item.number), datetime.now(UTC))
    ):
        return "failure_ledger"
    return None


def _is_under_cap(item: Item) -> bool:
    raw = item.job_record.get(StageRecordKey.SIZE)
    if not raw:
        return False
    try:
        data = json.loads(raw)
    except ValueError:
        return False
    if not isinstance(data, dict):
        return False
    paths = data.get("paths")
    if isinstance(paths, list) and paths and all(isinstance(p, int) for p in paths):
        return all(p <= _MAX_CHANGES_PER_GROUP for p in paths)
    max_changes = data.get("max_changes")
    return isinstance(max_changes, int) and max_changes <= _MAX_CHANGES_PER_GROUP


def _classify_item(
    item: Item,
    *,
    failures: FailureLedger | None = None,
    repo: str = "",
) -> tuple[str, str] | None:
    if _is_excluded(item):
        return None
    non_size = _non_size_cause(item)
    size_cause = _has_size_cause(item, failures=failures, repo=repo)
    explicit_split = (
        _NEEDS_SPLIT_LABEL in item.labels
        or item.job_record.get(StageRecordKey.NEEDS_SPLIT) == "true"
    )
    if non_size is not None and size_cause is None:
        return "skipped", non_size
    if size_cause is None and not explicit_split:
        return None
    if _is_under_cap(item):
        return "skipped", "under_cap"
    return "split", (size_cause or _NEEDS_SPLIT_LABEL)


def split_is_due(
    items: Sequence[Item],
    *,
    running_split_items: Collection[int] = (),
    failures: FailureLedger | None = None,
    repo: str = "",
) -> bool:
    """Return True when a repository has an eligible split candidate with no running unit."""
    running = set(running_split_items)
    for item in items:
        if item.number in running:
            continue
        verdict = _classify_item(item, failures=failures, repo=repo)
        if verdict is not None and verdict[0] == "split":
            return True
    return False


def _has_cycle(parts: Sequence[SplitPart]) -> bool:
    n = len(parts)
    state: list[int] = [0] * n

    def _visit(idx: int) -> bool:
        if state[idx] == 1:
            return True
        if state[idx] == 2:
            return False
        state[idx] = 1
        for dep in parts[idx].depends_on_parts:
            if _visit(dep):
                return True
        state[idx] = 2
        return False

    return any(state[idx] == 0 and _visit(idx) for idx in range(n))


def _check_part_bounds(parts: Sequence[SplitPart]) -> list[str]:
    errors: list[str] = []
    if not (_MIN_PARTS_PER_ITEM <= len(parts) <= _MAX_PARTS_PER_ITEM):
        errors.append(
            f"Expected {_MIN_PARTS_PER_ITEM}..{_MAX_PARTS_PER_ITEM} parts, got {len(parts)}."
        )
    for idx, part in enumerate(parts):
        if not part.title.strip():
            errors.append(f"Part {idx} title is empty.")
        if not part.criteria_ids:
            errors.append(f"Part {idx} has no criteria_ids.")
        for grp_idx, group in enumerate(part.task_groups):
            if len(group) > _MAX_CHANGES_PER_GROUP:
                errors.append(f"Part {idx} group {grp_idx} exceeds {_MAX_CHANGES_PER_GROUP} paths.")
        for dep in part.depends_on_parts:
            if dep == idx or dep < 0 or dep >= len(parts):
                errors.append(f"Part {idx} has out-of-range dependency {dep}.")
    return errors


def _validate_plan(plan: SplitPlan, criteria: tuple[str, ...]) -> list[str]:
    errors = _check_part_bounds(plan.parts)
    if not errors and _has_cycle(plan.parts):
        errors.append("Part dependency graph contains a cycle.")
    seen: list[str] = [cid for part in plan.parts for cid in part.criteria_ids]
    if criteria:
        expected = list(criteria)
        missing = [c for c in expected if c not in seen]
        duplicates = sorted({c for c in seen if seen.count(c) > 1})
        unknown = [c for c in seen if c not in expected]
        if missing:
            errors.append(f"Missing criteria: {', '.join(missing)}.")
        if duplicates:
            errors.append(f"Duplicate criteria: {', '.join(duplicates)}.")
        if unknown:
            errors.append(f"Unknown criteria: {', '.join(unknown)}.")
    return errors


def _call_model(
    model: Any,
    item: Item,
    criteria: tuple[str, ...],
    problems: Sequence[str],
    budget: _Budget,
) -> SplitPlan:
    payload = json.dumps(
        {
            "number": item.number,
            "title": item.title,
            "body": item.body,
            "criteria": list(criteria),
            "min_parts": _MIN_PARTS_PER_ITEM,
            "max_parts": _MAX_PARTS_PER_ITEM,
            "max_changes_per_group": _MAX_CHANGES_PER_GROUP,
            "problems": list(problems),
        },
        ensure_ascii=False,
    )
    system = load_task_prompt(_TASK_PROMPT)
    reply = model.chat_structured(system=system, prompt=payload, schema=SplitPlan)
    usage = getattr(model, "calls", None)
    if isinstance(usage, list) and usage:
        last = usage[-1]
        in_tok = int(getattr(last, "input_tokens", 0) or 0)
        out_tok = int(getattr(last, "output_tokens", 0) or 0)
        budget.tokens_by_item[item.number] = (
            budget.tokens_by_item.get(item.number, 0) + in_tok + out_tok
        )
        budget.cost_usd += float(getattr(last, "cost_usd", 0.0) or 0.0)
    if isinstance(reply, SplitPlan):
        return reply
    return SplitPlan.model_validate(reply)


def _plan_with_repair(
    model: Any,
    item: Item,
    budget: _Budget,
) -> tuple[SplitPlan | None, str | None]:
    criteria = _extract_criteria(item.body)
    first = _call_model(model, item, criteria, (), budget)
    errors = _validate_plan(first, criteria)
    if not errors:
        return first, None
    if budget.tokens_by_item.get(item.number, 0) >= _MAX_TOKENS_PER_ITEM:
        return None, "item_token_cap"
    if budget.cost_usd >= CONST_ROADMAP_SPLIT_MAX_RUN_COST_USD:
        return None, "run_cost_cap"
    repaired = _call_model(model, item, criteria, errors, budget)
    retry_errors = _validate_plan(repaired, criteria)
    if not retry_errors:
        return repaired, None
    return None, "; ".join(retry_errors)


def _existing_parts(item: Item, current_hash: str) -> dict[int, int]:
    if item.job_record.get(SplitRecordKey.INPUT_HASH) != current_hash:
        return {}
    raw = item.job_record.get(SplitRecordKey.PARTS)
    if not raw:
        return {}
    try:
        entries = json.loads(raw)
    except ValueError:
        return {}
    if not isinstance(entries, list):
        return {}
    result: dict[int, int] = {}
    for entry in entries:
        if (
            isinstance(entry, dict)
            and isinstance(entry.get("index"), int)
            and isinstance(entry.get("number"), int)
        ):
            result[entry["index"]] = entry["number"]
    return result


def _count_filed_today(items: Sequence[Item], now: datetime) -> int:
    cutoff = now - timedelta(hours=24)
    total = 0
    for item in items:
        raw_at = item.job_record.get(SplitRecordKey.FILED_AT)
        raw_parts = item.job_record.get(SplitRecordKey.PARTS)
        if not raw_at or not raw_parts:
            continue
        try:
            dt = datetime.fromisoformat(raw_at)
            parts = json.loads(raw_parts)
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        if dt >= cutoff and isinstance(parts, list):
            total += len(parts)
    return total


def _part_body(parent_number: int, part: SplitPart, filed_map: dict[int, int]) -> str:
    split_line = MESSAGES.roadmap.refine_deferred_split_from.format(number=parent_number)
    deps = [f"#{parent_number}"]
    deps.extend(f"#{filed_map[dep]}" for dep in part.depends_on_parts if dep in filed_map)
    criteria_lines = "\n".join(f"- {cid}" for cid in part.criteria_ids)
    sections = [
        split_line,
        part.body.strip(),
        f"## Acceptance Criteria\n\n{criteria_lines}",
        f"## Dependencies\n\nDepends on {', '.join(deps)}.",
    ]
    return "\n\n".join(section for section in sections if section)


def _checkpoint_parts(
    store: RoadmapStore,
    item: Item,
    current_hash: str,
    filed_map: dict[int, int],
    now: datetime,
) -> None:
    serialized = json.dumps([{"index": idx, "number": filed_map[idx]} for idx in sorted(filed_map)])
    store.set_marks(
        item,
        {
            SplitRecordKey.INPUT_HASH: current_hash,
            SplitRecordKey.PARTS: serialized,
            SplitRecordKey.FILED_AT: now.isoformat(),
        },
    )


def _file_part(
    store: RoadmapStore,
    *,
    repo: str,
    parent: Item,
    part: SplitPart,
    filed_map: dict[int, int],
) -> int:
    body = _part_body(parent.number, part, filed_map)
    candidate = NewCandidate(
        title=part.title,
        body=body,
        source=f"#{parent.number}",
        apart=frozenset((parent.number, *filed_map.values())),
    )
    candidate.refuse_secrets()
    candidate.refuse_long_summary()
    candidate.refuse_task_scope()
    priority = parent.priority or "P2-Medium"
    value = parent.value or "Medium"
    effort = parent.effort or "Medium"
    type_label = requested_labels(part.title)[0]
    decision = IntakeDecision(
        subject=Subject(title=part.title, body=candidate.filed_body(), new=candidate),
        outcome=Outcome.PLACE,
        parent=parent.number,
        priority=priority,
        labels=(type_label,) if type_label else (),
        fields=(
            (ItemField.STATUS, "New"),
            (ItemField.PRIORITY, priority),
            (ItemField.VALUE, value),
            (ItemField.EFFORT, effort),
        ),
    )
    created: list[int] = []
    apply_intake(store, IntakePlan(decisions=(decision,)), repo=repo, on_filed=created.append)
    return created[0]


def _parent_comment(item: Item, reason: str, parts_count: int) -> str:
    defects = _plan_defect_count(item)
    detail = reason if defects < 2 else f"{reason} ({defects} stops)"
    return MESSAGES.roadmap.split_parent_comment.format(
        marker=CONST_ROADMAP_SPLIT_COMMENT_MARKER,
        number=item.number,
        reason=detail,
        parts=parts_count,
        days=_SPLIT_WINDOW_DAYS,
    )


def _process_one_item(
    store: RoadmapStore,
    item: Item,
    *,
    repo: str,
    model: Any,
    reason: str,
    plan_only: bool,
    budget: _Budget,
    now: datetime,
) -> SplitEntry:
    if item.milestone is not None:
        if not plan_only:
            store.job_comment(
                CommentTarget.issue(item.number),
                JobComment(
                    job=CommentJob.SPLIT,
                    key=f"split-{item.number}",
                    kind=CommentKind.EVENT,
                    body=_parent_comment(item, reason, 0),
                ),
            )
        return SplitEntry(number=item.number, action="commented", reason=reason)
    plan, err = _plan_with_repair(model, item, budget)
    if plan is None:
        return SplitEntry(number=item.number, action="failed", reason=err or "invalid_plan")
    if plan_only:
        return SplitEntry(number=item.number, action="planned", reason=reason, parts=plan.parts)
    current_hash = split_input_hash(item)
    filed_map = _existing_parts(item, current_hash)
    for idx, part in enumerate(plan.parts):
        if idx in filed_map:
            continue
        if budget.filed_today >= _MAX_PARTS_PER_DAY:
            break
        child = _file_part(store, repo=repo, parent=item, part=part, filed_map=filed_map)
        filed_map[idx] = child
        budget.filed_today += 1
        _checkpoint_parts(store, item, current_hash, filed_map, now)
    ordered = tuple(filed_map[idx] for idx in sorted(filed_map))
    store.job_comment(
        CommentTarget.issue(item.number),
        JobComment(
            job=CommentJob.SPLIT,
            key=f"split-{item.number}",
            kind=CommentKind.EVENT,
            body=_parent_comment(item, reason, len(ordered)),
        ),
    )
    return SplitEntry(
        number=item.number,
        action="split",
        reason=reason,
        parts=plan.parts,
        filed_numbers=ordered,
    )


def _select_candidates(
    items: Sequence[Item],
    *,
    item_number: int | None,
    failures: FailureLedger | None,
    repo: str,
) -> list[tuple[Item, str, str]]:
    found: list[tuple[Item, str, str]] = []
    for candidate in sorted(items, key=lambda i: i.number):
        if item_number is not None and candidate.number != item_number:
            continue
        verdict = _classify_item(candidate, failures=failures, repo=repo)
        if verdict is not None:
            found.append((candidate, verdict[0], verdict[1]))
    return found


def dry_run_split(
    repo: str,
    *,
    item: int | None = None,
    limit: int | None = None,
) -> SplitResult:
    """Return an empty dry-run `SplitResult` making zero external requests."""
    _ = (item, limit)
    return SplitResult(repo=repo, dry_run=True)


def run_split(
    store: RoadmapStore,
    *,
    repo: str,
    source: Path,
    model: Any = None,
    item_number: int | None = None,
    limit: int | None = None,
    plan_only: bool = False,
    failures: FailureLedger | None = None,
    now: datetime | None = None,
    spent_usd: float = 0.0,
) -> SplitResult:
    """Inspect open items on `store` and split qualifying stalled items into 2 to 5 parts.
    `spent_usd` is the USD that the run spent in its earlier repositories, which the cost bound of
    the run counts; the result holds the USD of this call only (#8884)."""
    _ = source
    at = now or datetime.now(UTC)
    cap = (
        CONST_ROADMAP_SPLIT_MAX_ITEMS_PER_RUN
        if limit is None
        else min(limit, CONST_ROADMAP_SPLIT_MAX_ITEMS_PER_RUN)
    )
    items = store.open_items()
    candidates = _select_candidates(items, item_number=item_number, failures=failures, repo=repo)
    active_model = model
    budget = _Budget(cost_usd=spent_usd, filed_today=_count_filed_today(items, at))
    entries: list[SplitEntry] = []
    processed = 0
    stopped: str | None = None
    for candidate, kind, reason in candidates:
        if kind == "skipped":
            entries.append(SplitEntry(number=candidate.number, action="skipped", reason=reason))
            continue
        if processed >= cap:
            stopped = f"item bound ({cap})"
            break
        if budget.filed_today >= _MAX_PARTS_PER_DAY:
            stopped = f"daily bound ({_MAX_PARTS_PER_DAY})"
            break
        if budget.cost_usd >= CONST_ROADMAP_SPLIT_MAX_RUN_COST_USD:
            stopped = f"cost bound ({CONST_ROADMAP_SPLIT_MAX_RUN_COST_USD:.2f})"
            break
        if active_model is None and candidate.milestone is None:
            from devops_cli.ai.client.factory import get_llm_client
            from devops_cli.config.settings import load_settings

            cfg = load_settings().ai.for_task("refine")
            active_model = get_llm_client(task="split", config=cfg)
        entry = _process_one_item(
            store,
            candidate,
            repo=repo,
            model=active_model,
            reason=reason,
            plan_only=plan_only,
            budget=budget,
            now=at,
        )
        entries.append(entry)
        processed += 1
    # A plan run reads no change, writes no mark and counts nothing, and it starts the series at
    # zero (#10049); a live run measures the split items whose 7 days ended (#8307).
    if plan_only:
        start_useful_count(UsefulRow.SPLIT)
    else:
        measure_useful(store, row=UsefulRow.SPLIT, now=at, write=True)
    return SplitResult(
        repo=repo,
        entries=tuple(entries),
        stopped_reason=stopped,
        tokens=sum(budget.tokens_by_item.values()),
        cost_usd=budget.cost_usd - spent_usd,
    )


def render_split_plan(result: SplitResult) -> str:
    """Format `result` as concise human-readable text."""
    lines: list[str] = []
    for entry in result.entries:
        heading = MESSAGES.roadmap.split_summary_heading.format(
            number=entry.number, action=entry.action
        )
        suffix = f" ({entry.reason})" if entry.reason else ""
        lines.append(f"{heading}{suffix}")
        for idx, part in enumerate(entry.parts, start=1):
            lines.append(f"  {idx}. {part.title} [{', '.join(part.criteria_ids)}]")
    if result.stopped_reason:
        lines.append(MESSAGES.roadmap.split_stopped.format(reason=result.stopped_reason))
    return "\n".join(lines) or f"Split checked {result.repo}: 0 stalled items."
