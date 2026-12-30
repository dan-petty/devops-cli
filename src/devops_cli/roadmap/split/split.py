"""Split stalled roadmap items into smaller sub-issues via intake (#4819).

A run can stop between any two writes, so a split keeps its plan in the job record of the parent.
The mark `split.plan` is there from before the first create until after the comment on the parent.
The next run ends such a split. It asks the model for no second plan. It takes each part that is on
record in `split.parts`, and each part that an issue already holds, which the marker in the body of
the part tells. It files only the other parts.

A split that ended keeps `split.parts` and loses `split.plan`. When its parts are closed, no run
splits the item again by itself, because each new plan holds the delivered criteria too. Only
`--item` splits it again.
"""

from __future__ import annotations

import json
import logging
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
    CONST_ROADMAP_COMMIT_TYPE_LABELS,
    CONST_ROADMAP_SPLIT_COMMENT_MARKER,
    CONST_ROADMAP_SPLIT_MAX_ITEMS_PER_RUN,
    CONST_ROADMAP_SPLIT_MAX_RUN_COST_USD,
)
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import SecurityError, ValidationError
from devops_cli.lang.en import MESSAGES
from devops_cli.roadmap.body_hash import hash_text
from devops_cli.roadmap.intake.intake import (
    IntakeDecision,
    IntakePlan,
    NewCandidate,
    Outcome,
    Subject,
    apply_intake,
    raise_for_failed_placements,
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
from devops_cli.roadmap.trust import is_trusted

if TYPE_CHECKING:
    from devops_cli.roadmap.run import FailureLedger

logger = logging.getLogger(__name__)

_TASK_PROMPT: Final[str] = "roadmap_split.md"
_MIN_PARTS_PER_ITEM: Final[int] = 2
_MAX_PARTS_PER_ITEM: Final[int] = 5
_MAX_PARTS_PER_DAY: Final[int] = 10
_MAX_CHANGES_PER_GROUP: Final[int] = 5
_MAX_TOKENS_PER_ITEM: Final[int] = 300_000
_SPLIT_WINDOW_DAYS: Final[int] = 7
_NEEDS_SPLIT_LABEL: Final[str] = "needs-split"
_TOO_LARGE_LABEL: Final[str] = "too-large"
_PARTS_CLOSED: Final[str] = "parts_closed"

_REQUIREMENT_RE: Final[re.Pattern[str]] = re.compile(
    r"^### Requirement:[ \t]*(.+?)[ \t]*$", re.MULTILINE
)

_NON_SIZE_CLASSES: Final[frozenset[str]] = frozenset(
    {
        "ci_infra",
        "network",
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
    stopped: str | None = None


@dataclass
class _OpenSplit:
    """A split that has not ended: its plan, the input hash of the plan, the number of each part on
    record (`filed`), and of each part that an issue holds and the record does not name (`found`)."""

    plan: SplitPlan
    input_hash: str
    filed: dict[int, int] = field(default_factory=dict)
    found: dict[int, int] = field(default_factory=dict)

    @property
    def has_part(self) -> bool:
        """Whether a part of the plan exists, so only this plan can end the split."""
        return bool(self.filed or self.found)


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


def _recorded_plan(item: Item) -> SplitPlan | None:
    """The plan of a split of `item` that has not ended, or None. The record is text in the body of
    the issue, which its author can edit. So the plan of an item that an account with no write
    access opened is not read: the split would file its text as an issue of the Service."""
    raw = item.job_record.get(SplitRecordKey.PLAN)
    if not raw or not is_trusted(item):
        return None
    try:
        return SplitPlan.model_validate_json(raw)
    except ValueError:
        logger.warning("The split plan recorded on #%d is not a plan.", item.number)
        return None


def _is_excluded(item: Item, *, half_split: bool) -> bool:
    return (
        (item.is_tracker and not half_split)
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
    half_split: bool = False,
    named: bool = False,
) -> tuple[str, str] | None:
    """The kind and the reason of `item`, or None. An item is `half_split` when a part of a split
    that has not ended exists. Its own parts make it a tracker, and no later change of the item
    takes the missing parts out, so it needs no cause. An item with parts on record that is no
    tracker any more is split again only when the caller `named` it."""
    if _is_excluded(item, half_split=half_split):
        return None
    non_size = _non_size_cause(item)
    size_cause = _has_size_cause(item, failures=failures, repo=repo)
    explicit_split = (
        _NEEDS_SPLIT_LABEL in item.labels
        or item.job_record.get(StageRecordKey.NEEDS_SPLIT) == "true"
    )
    if half_split:
        return "split", (size_cause or _NEEDS_SPLIT_LABEL)
    if non_size is not None and size_cause is None:
        return "skipped", non_size
    if size_cause is None and not explicit_split:
        return None
    if _existing_parts(item) and not named:
        return "skipped", _PARTS_CLOSED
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
    """Return True when a repository has an eligible split candidate with no running unit. The test
    of a half split item reads only its record."""
    running = set(running_split_items)
    for item in items:
        if item.number in running:
            continue
        half_split = _recorded_plan(item) is not None and bool(_existing_parts(item))
        verdict = _classify_item(item, failures=failures, repo=repo, half_split=half_split)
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
        elif requested_labels(part.title)[0] is None:
            errors.append(
                f"Part {idx} title has no known type. "
                f"Use one of: {', '.join(CONST_ROADMAP_COMMIT_TYPE_LABELS)}."
            )
        if not part.criteria_ids:
            errors.append(f"Part {idx} has no criteria_ids.")
        for grp_idx, group in enumerate(part.task_groups):
            if len(group) > _MAX_CHANGES_PER_GROUP:
                errors.append(f"Part {idx} group {grp_idx} exceeds {_MAX_CHANGES_PER_GROUP} paths.")
        for dep in part.depends_on_parts:
            if dep == idx or dep < 0 or dep >= len(parts):
                errors.append(f"Part {idx} has out-of-range dependency {dep}.")
    return errors


def _refused_parts(item: Item, parts: Sequence[SplitPart]) -> list[str]:
    """Why intake refuses to file a part. A run that files the parts before such a part stops at it
    each time, so the plan is repaired before the first create."""
    errors: list[str] = []
    for idx, part in enumerate(parts):
        try:
            _part_candidate(item, part, idx, "", {})
        except (SecurityError, ValidationError) as exc:
            errors.append(f"Part {idx}: {exc}")
    return errors


def _validate_plan(plan: SplitPlan, item: Item) -> list[str]:
    criteria = _extract_criteria(item.body)
    errors = [*_check_part_bounds(plan.parts), *_refused_parts(item, plan.parts)]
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
    errors = _validate_plan(first, item)
    if not errors:
        return first, None
    if budget.tokens_by_item.get(item.number, 0) >= _MAX_TOKENS_PER_ITEM:
        return None, "item_token_cap"
    if budget.cost_usd >= CONST_ROADMAP_SPLIT_MAX_RUN_COST_USD:
        return None, "run_cost_cap"
    repaired = _call_model(model, item, criteria, errors, budget)
    retry_errors = _validate_plan(repaired, item)
    if not retry_errors:
        return repaired, None
    return None, "; ".join(retry_errors)


def _existing_parts(item: Item) -> dict[int, int]:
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


def _part_marker(parent_number: int, index: int, input_hash: str) -> str:
    """The hidden line that names part `index` of the plan with `input_hash`. A run that stopped
    after a create finds the issue by it, and a part of an earlier plan does not match."""
    return f"<!-- split-part item={parent_number} index={index} plan={input_hash[:12]} -->"


def _part_body(
    parent_number: int, part: SplitPart, index: int, input_hash: str, filed_map: dict[int, int]
) -> str:
    split_line = MESSAGES.roadmap.refine_deferred_split_from.format(number=parent_number)
    deps = [f"#{parent_number}"]
    deps.extend(f"#{filed_map[dep]}" for dep in part.depends_on_parts if dep in filed_map)
    criteria_lines = "\n".join(f"- {cid}" for cid in part.criteria_ids)
    sections = [
        f"{_part_marker(parent_number, index, input_hash)}\n{split_line}",
        part.body.strip(),
        f"## Acceptance Criteria\n\n{criteria_lines}",
        f"## Dependencies\n\nDepends on {', '.join(deps)}.",
    ]
    return "\n\n".join(section for section in sections if section)


def _checkpoint_parts(store: RoadmapStore, item: Item, split: _OpenSplit, now: datetime) -> None:
    filed = split.filed
    serialized = json.dumps([{"index": idx, "number": filed[idx]} for idx in sorted(filed)])
    store.set_marks(
        item,
        {
            SplitRecordKey.PARTS: serialized,
            SplitRecordKey.FILED_AT: now.isoformat(),
        },
    )


def _part_candidate(
    parent: Item, part: SplitPart, index: int, input_hash: str, filed_map: dict[int, int]
) -> NewCandidate:
    """The candidate that intake files for `part`. A text that intake refuses raises."""
    candidate = NewCandidate(
        title=part.title,
        body=_part_body(parent.number, part, index, input_hash, filed_map),
        source=f"#{parent.number}",
        apart=frozenset((parent.number, *filed_map.values())),
    )
    candidate.refuse_secrets()
    candidate.refuse_long_summary()
    candidate.refuse_task_scope()
    return candidate


def _file_part(
    store: RoadmapStore, *, repo: str, parent: Item, split: _OpenSplit, index: int
) -> int:
    """File part `index` as a sub-issue of `parent` and return its number. A failed write raises,
    so no part without its link goes on record."""
    part = split.plan.parts[index]
    candidate = _part_candidate(parent, part, index, split.input_hash, split.filed)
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
    applied = apply_intake(
        store, IntakePlan(decisions=(decision,)), repo=repo, on_filed=created.append
    )
    raise_for_failed_placements(applied)
    return created[0]


def _link_part(store: RoadmapStore, parent: Item, number: int) -> int:
    """Make the filed part `number` a sub-issue of `parent` when it has no parent, and return
    `number`. The read is fresh: the listing can be older than the link, and GitHub refuses a
    second link."""
    part = store.issue(number, fresh=True)
    if part is not None and part.parent is None:
        store.add_sub_issue(parent.number, number)
    return number


def _stopped_split(store: RoadmapStore, item: Item) -> _OpenSplit | None:
    """The split of `item` that an earlier run began and did not end, or None. A part that is not
    on record is the oldest issue, open or closed, whose body starts with the marker of the part:
    an issue that quotes a marker in its text is no part. The author must be one that the jobs
    trust, because any account can copy a marker into an issue."""
    plan = _recorded_plan(item)
    if plan is None:
        return None
    input_hash = item.job_record.get(SplitRecordKey.INPUT_HASH) or ""
    split = _OpenSplit(plan, input_hash, filed=_existing_parts(item))
    markers = {
        idx: _part_marker(item.number, idx, input_hash)
        for idx in range(len(plan.parts))
        if idx not in split.filed
    }
    for issue in sorted(store.issues(), key=lambda issue: issue.number):
        for idx, marker in markers.items():
            if issue.body.startswith(marker) and is_trusted(issue):
                split.found.setdefault(idx, issue.number)
    return split


def _begin_split(store: RoadmapStore, item: Item, plan: SplitPlan, *, write: bool) -> _OpenSplit:
    """Record `plan` before the first create. A part of an earlier split is no part of this one."""
    split = _OpenSplit(plan, split_input_hash(item))
    if write:
        store.set_marks(
            item,
            {
                SplitRecordKey.INPUT_HASH: split.input_hash,
                SplitRecordKey.PLAN: plan.model_dump_json(),
                SplitRecordKey.PARTS: None,
                SplitRecordKey.FILED_AT: None,
            },
        )
    return split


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


def _comment_on_parent(store: RoadmapStore, item: Item, reason: str, parts_count: int) -> None:
    store.job_comment(
        CommentTarget.issue(item.number),
        JobComment(
            job=CommentJob.SPLIT,
            key=f"split-{item.number}",
            kind=CommentKind.EVENT,
            body=_parent_comment(item, reason, parts_count),
        ),
    )


def _file_missing_parts(
    store: RoadmapStore, item: Item, split: _OpenSplit, *, repo: str, budget: _Budget, now: datetime
) -> None:
    """File, link and record each part that is not on record, one part at a time."""
    for idx in range(len(split.plan.parts)):
        if idx in split.filed:
            continue
        if idx in split.found:
            number = _link_part(store, item, split.found[idx])
        else:
            number = _file_part(store, repo=repo, parent=item, split=split, index=idx)
        split.filed[idx] = number
        budget.filed_today += 1
        _checkpoint_parts(store, item, split, now)


def _process_one_item(
    store: RoadmapStore,
    item: Item,
    *,
    split: _OpenSplit | None,
    repo: str,
    model: Any,
    reason: str,
    plan_only: bool,
    budget: _Budget,
    now: datetime,
) -> SplitEntry:
    # With no part, a change of the item since the plan gives a new plan.
    if split is not None and not split.has_part and split.input_hash != split_input_hash(item):
        split = None
    if item.milestone is not None and (split is None or not split.has_part):
        if not plan_only:
            _comment_on_parent(store, item, reason, 0)
        return SplitEntry(number=item.number, action="commented", reason=reason)
    if split is None:
        plan, err = _plan_with_repair(model, item, budget)
        if plan is None:
            return SplitEntry(number=item.number, action="failed", reason=err or "invalid_plan")
        split = _begin_split(store, item, plan, write=not plan_only)
    parts = split.plan.parts
    if plan_only:
        return SplitEntry(number=item.number, action="planned", reason=reason, parts=parts)
    if budget.filed_today + len(parts) - len(split.filed) > _MAX_PARTS_PER_DAY:
        budget.stopped = f"daily bound ({_MAX_PARTS_PER_DAY})"
        return SplitEntry(number=item.number, action="skipped", reason=budget.stopped)
    _file_missing_parts(store, item, split, repo=repo, budget=budget, now=now)
    ordered = tuple(split.filed[idx] for idx in sorted(split.filed))
    _comment_on_parent(store, item, reason, len(ordered))
    store.set_marks(item, {SplitRecordKey.PLAN: None})
    return SplitEntry(
        number=item.number,
        action="split",
        reason=reason,
        parts=parts,
        filed_numbers=ordered,
    )


def _select_candidates(
    store: RoadmapStore,
    items: Sequence[Item],
    *,
    item_number: int | None,
    failures: FailureLedger | None,
    repo: str,
) -> list[tuple[Item, _OpenSplit | None, str, str]]:
    found: list[tuple[Item, _OpenSplit | None, str, str]] = []
    for candidate in sorted(items, key=lambda i: i.number):
        if item_number is not None and candidate.number != item_number:
            continue
        split = _stopped_split(store, candidate)
        verdict = _classify_item(
            candidate,
            failures=failures,
            repo=repo,
            half_split=split is not None and split.has_part,
            named=item_number is not None,
        )
        if verdict is not None:
            found.append((candidate, split, verdict[0], verdict[1]))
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
    candidates = _select_candidates(
        store, items, item_number=item_number, failures=failures, repo=repo
    )
    active_model = model
    budget = _Budget(cost_usd=spent_usd, filed_today=_count_filed_today(items, at))
    entries: list[SplitEntry] = []
    processed = 0
    stopped: str | None = None
    for candidate, split, kind, reason in candidates:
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
            split=split,
            repo=repo,
            model=active_model,
            reason=reason,
            plan_only=plan_only,
            budget=budget,
            now=at,
        )
        entries.append(entry)
        processed += entry.action != "skipped"
        if budget.stopped is not None:
            stopped = budget.stopped
            break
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
        if entry.reason == _PARTS_CLOSED:
            lines.append(
                MESSAGES.roadmap.split_parts_closed.format(repo=result.repo, number=entry.number)
            )
        for idx, part in enumerate(entry.parts, start=1):
            lines.append(f"  {idx}. {part.title} [{', '.join(part.criteria_ids)}]")
    if result.stopped_reason:
        lines.append(MESSAGES.roadmap.split_stopped.format(reason=result.stopped_reason))
    return "\n".join(lines) or f"Split checked {result.repo}: 0 stalled items."
