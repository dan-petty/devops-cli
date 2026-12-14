"""Resolve `refine_judge` verdicts by whether they hold in later roadmap records (#5905)."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic.alias_generators import to_camel

from devops_cli.exceptions import GitHubUnreadError
from devops_cli.github.rate_limiter import GRAPHQL_RATE_LIMIT_SELECTION
from devops_cli.github.session import get_github_session
from devops_cli.k8s.logql import execute_loki_query, parse_logql_query
from devops_cli.roadmap.stores.store import JudgeVerdict

if TYPE_CHECKING:
    from devops_cli.github.repo_ref import RepoRef
    from devops_cli.roadmap.pr_verdict import GraphQLReads

_PLANNED_LABEL: Final = "status/planned"
_NEW_LABEL: Final = "status/new"
_TIMELINE_LABELS: Final[frozenset[str]] = frozenset({_PLANNED_LABEL, _NEW_LABEL})
_LOKI_LINE_LIMIT: Final = 1000
_PAGE_SIZE: Final = 100

_ITEM_TIMELINE_QUERY: Final = f"""
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {{
  {GRAPHQL_RATE_LIMIT_SELECTION}
  repository(owner: $owner, name: $name) {{
    issue(number: $number) {{
      timelineItems(itemTypes: [LABELED_EVENT], first: {_PAGE_SIZE}, after: $cursor) {{
        pageInfo {{ hasNextPage endCursor }}
        nodes {{
          ... on LabeledEvent {{
            createdAt
            label {{ name }}
          }}
        }}
      }}
    }}
  }}
}}
"""
_RESULT_PAIR_RE: Final[re.Pattern[str]] = re.compile(r"([a-z_]+)=([^\s]+)")
_EPOCH_ZERO_CUTOFF: Final = 1_000_000_000_000


class JudgeOutcome(StrEnum):
    """Outcome of one `refine_judge` verdict resolved from later roadmap records."""

    HELD = "held"
    NOT_HELD = "not_held"
    OPEN = "open"


class JudgeVerdictRecord(BaseModel):
    """One `refine_judge` model verdict recorded on a roadmap job result line."""

    model_config = ConfigDict(frozen=True)

    repo: str | None = Field(description="Repository in `owner/name` form, or None")
    item: int = Field(description="Issue number reviewed by the judge")
    verdict: JudgeVerdict = Field(description="`approved` or `refused`")
    at: datetime = Field(description="UTC timestamp of the judge result line")
    body_hash: str | None = Field(
        default=None, description="SHA-256 hex digest of the reviewed proposal"
    )


class ItemLabelEvent(BaseModel):
    """One `status/planned` or `status/new` label event on an item timeline."""

    model_config = ConfigDict(frozen=True)

    repo: str | None = Field(description="Repository in `owner/name` form, or None")
    item: int = Field(description="Issue number of the timeline event")
    label: str = Field(description="Label name (`status/planned` or `status/new`)")
    at: datetime = Field(description="UTC timestamp when the label was added")


class JudgeVerdictSummary(BaseModel):
    """Counts of `refine_judge` verdicts and resolved outcomes for one workflow row."""

    model_config = ConfigDict(frozen=True)

    approved: int = Field(description="Approved verdicts in the window")
    refused: int = Field(description="Refused verdicts in the window")
    held: int = Field(description="Verdicts confirmed as held")
    not_held: int = Field(description="Verdicts shown not to hold")
    open: int = Field(description="Verdicts with no outcome yet")


class JudgeOutcomeRead(BaseModel):
    """Result lines and item label events used to grade `refine_judge`."""

    model_config = ConfigDict(frozen=True)

    records: list[JudgeVerdictRecord] = Field(description="Judge verdicts in the window")
    label_events: list[ItemLabelEvent] = Field(description="Item label events in the window")


class _GqlModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, validate_by_name=True, frozen=True)


class _LabelName(_GqlModel):
    name: str


class _LabeledNode(_GqlModel):
    created_at: datetime
    label: _LabelName


class _PageInfo(_GqlModel):
    has_next_page: bool = False
    end_cursor: str | None = None


class _Timeline(_GqlModel):
    page_info: _PageInfo = Field(default_factory=_PageInfo)
    nodes: list[_LabeledNode] = Field(default_factory=list)


class _IssueNode(_GqlModel):
    timeline_items: _Timeline | None = None


class _RepoNode(_GqlModel):
    issue: _IssueNode | None = None


class _TimelineData(_GqlModel):
    repository: _RepoNode | None = None


class _GqlError(_GqlModel):
    message: str = ""


class _TimelineAnswer(_GqlModel):
    data: _TimelineData | None = None
    errors: list[_GqlError] = Field(default_factory=list)


def _repo_key(repo: str | None) -> str:
    return (repo or "").casefold()


def _same_body(first: str | None, second: str | None) -> bool:
    return first is not None and second is not None and first == second


def _different_body(first: str | None, second: str | None) -> bool:
    return first is not None and second is not None and first != second


def _resolve_approved(
    record: JudgeVerdictRecord,
    after_verdicts: Sequence[JudgeVerdictRecord],
    after_events: Sequence[ItemLabelEvent],
) -> JudgeOutcome:
    signals: list[tuple[datetime, int, str]] = [
        (event.at, 0, event.label) for event in after_events if event.label in _TIMELINE_LABELS
    ]
    signals.extend(
        (other.at, 1, JudgeVerdict.REFUSED.value)
        for other in after_verdicts
        if other.verdict is JudgeVerdict.REFUSED
        and _different_body(record.body_hash, other.body_hash)
    )
    signals.sort(key=lambda entry: (entry[0], entry[1]))
    for _, _, signal in signals:
        return JudgeOutcome.HELD if signal == _PLANNED_LABEL else JudgeOutcome.NOT_HELD
    return JudgeOutcome.OPEN


def _resolve_refused(
    record: JudgeVerdictRecord,
    after_verdicts: Sequence[JudgeVerdictRecord],
    after_events: Sequence[ItemLabelEvent],
) -> JudgeOutcome:
    signals: list[tuple[datetime, int, str]] = [
        (event.at, 0, event.label) for event in after_events if event.label == _NEW_LABEL
    ]
    for other in after_verdicts:
        if other.verdict is not JudgeVerdict.APPROVED:
            continue
        if _different_body(record.body_hash, other.body_hash):
            signals.append((other.at, 1, JudgeOutcome.HELD.value))
        elif _same_body(record.body_hash, other.body_hash):
            signals.append((other.at, 1, JudgeOutcome.NOT_HELD.value))
    signals.sort(key=lambda entry: (entry[0], entry[1]))
    for _, _, outcome in signals:
        if outcome == _NEW_LABEL:
            return JudgeOutcome.HELD
        return JudgeOutcome(outcome)
    return JudgeOutcome.OPEN


def resolve_judge_outcomes(
    records: Sequence[JudgeVerdictRecord],
    label_events: Sequence[ItemLabelEvent] = (),
) -> list[tuple[JudgeVerdictRecord, JudgeOutcome]]:
    """Resolve each `refine_judge` verdict to `held`, `not_held`, or `open` without model calls."""
    verdicts_by_item: dict[tuple[str, int], list[tuple[int, JudgeVerdictRecord]]] = defaultdict(
        list
    )
    events_by_item: dict[tuple[str, int], list[ItemLabelEvent]] = defaultdict(list)
    for idx, rec in enumerate(records):
        verdicts_by_item[(_repo_key(rec.repo), rec.item)].append((idx, rec))
    for event in label_events:
        events_by_item[(_repo_key(event.repo), event.item)].append(event)

    resolved: list[tuple[JudgeVerdictRecord, JudgeOutcome]] = []
    for idx, rec in enumerate(records):
        key = (_repo_key(rec.repo), rec.item)
        after_verdicts = [
            other
            for other_idx, other in verdicts_by_item[key]
            if other.at > rec.at or (other.at == rec.at and other_idx > idx)
        ]
        after_events = [event for event in events_by_item[key] if event.at > rec.at]
        outcome = (
            _resolve_approved(rec, after_verdicts, after_events)
            if rec.verdict is JudgeVerdict.APPROVED
            else _resolve_refused(rec, after_verdicts, after_events)
        )
        resolved.append((rec, outcome))
    return resolved


def summarize_judge_verdicts(
    resolved: Sequence[tuple[JudgeVerdictRecord, JudgeOutcome]],
) -> JudgeVerdictSummary:
    """Count approved, refused, held, not_held, and open verdicts from resolved pairs."""
    approved = sum(1 for rec, _ in resolved if rec.verdict is JudgeVerdict.APPROVED)
    refused = sum(1 for rec, _ in resolved if rec.verdict is JudgeVerdict.REFUSED)
    held = sum(1 for _, out in resolved if out is JudgeOutcome.HELD)
    not_held = sum(1 for _, out in resolved if out is JudgeOutcome.NOT_HELD)
    open_count = sum(1 for _, out in resolved if out is JudgeOutcome.OPEN)
    return JudgeVerdictSummary(
        approved=approved,
        refused=refused,
        held=held,
        not_held=not_held,
        open=open_count,
    )


def _parse_judge_log_entry(
    line: str, stream: dict[str, str], ts_ns: str
) -> JudgeVerdictRecord | None:
    """Extract one `JudgeVerdictRecord` from a Loki result line or JSON payload."""
    fields: dict[str, str] = {}
    stripped = line.strip()
    if stripped.startswith("{"):
        try:
            payload = json.loads(stripped)
        except ValueError:
            payload = None
        if isinstance(payload, dict):
            if "message" in payload and isinstance(payload["message"], str):
                stripped = payload["message"].strip()
            else:
                fields = {k: str(v) for k, v in payload.items() if v is not None}
    if not fields:
        fields = dict(_RESULT_PAIR_RE.findall(stripped))
    job_name = fields.get("roadmap_job") or fields.get("job") or stream.get("roadmap_job")
    if job_name != "refine_judge":
        return None
    raw_verdict = fields.get("result")
    if raw_verdict not in (JudgeVerdict.APPROVED.value, JudgeVerdict.REFUSED.value):
        return None
    raw_item = (fields.get("item") or "").lstrip("#")
    if not raw_item.isdecimal():
        return None
    repo = fields.get("repo") or stream.get("repo") or None
    at = _parse_loki_timestamp(ts_ns)
    body_hash = fields.get("body_hash")
    return JudgeVerdictRecord(
        repo=repo,
        item=int(raw_item),
        verdict=JudgeVerdict(raw_verdict),
        at=at,
        body_hash=body_hash,
    )


def _parse_loki_timestamp(ts_ns: str) -> datetime:
    if ts_ns.isdecimal():
        value = int(ts_ns)
        seconds = value / 1_000_000_000 if value > _EPOCH_ZERO_CUTOFF else float(value)
        return datetime.fromtimestamp(seconds, tz=UTC)
    return datetime.fromisoformat(ts_ns).astimezone(UTC)


def read_judge_records_from_loki(
    span: timedelta,
    repo: RepoRef | None,
    loki_url: str,
    *,
    end: datetime,
    selector: str,
    line_prefix: str,
) -> list[JudgeVerdictRecord]:
    """Read individual `refine_judge` result lines in `[end - span, end]` from Loki."""
    start = end - span
    expr = f'{selector} |= "{line_prefix}" |= "job=refine_judge"'
    if repo is not None:
        expr += f' |= "repo={repo.display}"'
    query = parse_logql_query(expr)
    result = execute_loki_query(
        query,
        loki_url=loki_url,
        limit=_LOKI_LINE_LIMIT,
        start=str(int(start.timestamp() * 1_000_000_000)),
        end=str(int(end.timestamp() * 1_000_000_000)),
    )
    records: list[JudgeVerdictRecord] = []
    for entry in result.entries:
        parsed = _parse_judge_log_entry(entry.line, dict(entry.stream_labels), entry.timestamp)
        if parsed is not None:
            records.append(parsed)
    return records


def _timeline_page(
    reads: GraphQLReads, owner: str, name: str, number: int, cursor: str | None
) -> _Timeline | None:
    try:
        raw = reads.graphql(
            _ITEM_TIMELINE_QUERY,
            {"owner": owner, "name": name, "number": number, "cursor": cursor},
        )
        answer = _TimelineAnswer.model_validate(raw)
    except (OSError, ValidationError) as exc:
        raise GitHubUnreadError(f"GitHub GraphQL judge timeline read failed: {exc}") from exc
    if answer.errors:
        msg = "; ".join(err.message for err in answer.errors if err.message) or "GraphQL error"
        raise GitHubUnreadError(f"GitHub GraphQL judge timeline read failed: {msg}")
    if (
        answer.data is None
        or answer.data.repository is None
        or answer.data.repository.issue is None
    ):
        return None
    return answer.data.repository.issue.timeline_items


def read_item_label_events(
    reads: GraphQLReads,
    items: Sequence[tuple[str, int]],
    *,
    since: datetime,
) -> list[ItemLabelEvent]:
    """Read `status/planned` and `status/new` timeline events for each unique `(repo, item)`."""
    events: list[ItemLabelEvent] = []
    seen = sorted(set(items))
    for repo, number in seen:
        if "/" not in repo:
            continue
        owner, name = repo.split("/", 1)
        cursor: str | None = None
        while True:
            page = _timeline_page(reads, owner, name, number, cursor)
            if page is None:
                break
            for node in page.nodes:
                if node.label.name in _TIMELINE_LABELS and node.created_at >= since:
                    events.append(
                        ItemLabelEvent(
                            repo=repo,
                            item=number,
                            label=node.label.name,
                            at=node.created_at.astimezone(UTC),
                        )
                    )
            cursor = page.page_info.end_cursor if page.page_info.has_next_page else None
            if not cursor:
                break
    return events


def read_judge_outcomes(
    span: timedelta,
    repo: RepoRef | None,
    loki_url: str,
    *,
    end: datetime,
    selector: str,
    line_prefix: str,
    reads: GraphQLReads | None = None,
) -> JudgeOutcomeRead:
    """Read `refine_judge` result lines from Loki and item label events from GitHub."""
    records = read_judge_records_from_loki(
        span, repo, loki_url, end=end, selector=selector, line_prefix=line_prefix
    )
    items = [(rec.repo, rec.item) for rec in records if rec.repo]
    events: list[ItemLabelEvent] = []
    if items:
        client = reads if reads is not None else get_github_session().client
        events = read_item_label_events(client, items, since=end - span)
    return JudgeOutcomeRead(records=records, label_events=events)


__all__ = [
    "ItemLabelEvent",
    "JudgeOutcome",
    "JudgeOutcomeRead",
    "JudgeVerdictRecord",
    "JudgeVerdictSummary",
    "read_item_label_events",
    "read_judge_outcomes",
    "read_judge_records_from_loki",
    "resolve_judge_outcomes",
    "summarize_judge_verdicts",
]
