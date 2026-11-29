"""`devops roadmap resolve`: find, extract, and classify open questions on trusted items (#4805).

Reads open trusted items across five deterministic sources (`key_questions`, `pending_person`,
`judge_findings`, `stage_pending`, and trusted `comment`s), classifies each question through a
deterministic rule chain (`FORM`, `WAIT`, `P_STEP`, `OWNER`, `ANSWERABLE`), builds an index of
recorded owner decisions from ADR 0038 and dated owner comments, and records results resumably.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_CRITICAL_PRIORITY,
    CONST_ROADMAP_JOB_COMMENT_MARKERS,
    CONST_ROADMAP_OWNER_AGENT,
    CONST_ROADMAP_P0_PRIORITY,
    CONST_ROADMAP_P1_PRIORITY,
    CONST_ROADMAP_P2_PRIORITY,
    CONST_ROADMAP_P3_PRIORITY,
    CONST_ROADMAP_RESOLVE_COMMENT_MARKER,
    CONST_ROADMAP_STATUS_BLOCKED,
    CONST_ROADMAP_STATUS_IN_PROGRESS,
)
from devops_cli.core.repo import find_repo_root
from devops_cli.dry_run import PlannedRequest
from devops_cli.roadmap.body_hash import extract_section_and_outside
from devops_cli.roadmap.consolidate_apply import CONSOLIDATE_SECTION_START
from devops_cli.roadmap.refine.refine import body_questions
from devops_cli.roadmap.request_plan import resolve_requests
from devops_cli.roadmap.stores.store import (
    GitHubState,
    IssueComment,
    Item,
    JudgeVerdict,
    RefineRecordKey,
    ResolveRecordKey,
    RoadmapStore,
    StageRecordKey,
)
from devops_cli.roadmap.trust import is_trusted

if TYPE_CHECKING:
    from collections.abc import Iterable

_ADR_0038_RELATIVE: Final[Path] = (
    Path("docs") / "adr" / "0038-owner-decisions-on-what-agents-may-do.md"
)
_DEFAULT_ADR_0038: Final[Path] = Path(__file__).resolve().parents[3] / _ADR_0038_RELATIVE
_COOLDOWN: Final[timedelta] = timedelta(hours=24)
_REFINE_RECENT_WINDOW: Final[timedelta] = timedelta(hours=1)
_PENDING_PERSON_LINE_RE: Final = re.compile(
    r"^\s*[-*]\s+\[\s\]\s+(.+)$",
)
_ISO_DATE_RE: Final = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_OWNER_COMMENT_DECISION_RE: Final = re.compile(
    r'Owner\s+decision\s+(20\d{2}-\d{2}-\d{2})\s*:\s*["“](.+?)["”]',
    re.IGNORECASE,
)
_ADR_DECISION_RE: Final = re.compile(
    r"^###\s+(Decision\s+\d+)\s*\n+"
    r"-\s+\*\*Date:\*\*\s*(20\d{2}-\d{2}-\d{2})\s*\n+"
    r"-\s+\*\*Decision:\*\*\s*(.+?)\s*(?:\n|$)"
    r"(?:-\s+\*\*Limit:\*\*\s*(.+?)\s*(?:\n|$))?",
    re.MULTILINE,
)
_PRIORITY_ORDER: Final[dict[str, int]] = {
    CONST_ROADMAP_CRITICAL_PRIORITY: 0,
    CONST_ROADMAP_P0_PRIORITY: 0,
    CONST_ROADMAP_P1_PRIORITY: 1,
    CONST_ROADMAP_P2_PRIORITY: 2,
    CONST_ROADMAP_P3_PRIORITY: 3,
}

ALLOWED_OWNER_CLASS_SOURCES: Final[frozenset[str]] = frozenset(
    {
        "AGENTS.md:11",
        "AGENTS.md:16",
        "AGENTS.md:21",
        "CONTRIBUTING.md",
        "docs/adr/0013-releases-use-release-please-as-it-ships-and-agents-stay-out.md",
        "docs/adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md",
    }
)


class QuestionClass(StrEnum):
    """Five-way deterministic classification of an open roadmap question (#4805)."""

    FORM = "FORM"
    WAIT = "WAIT"
    P_STEP = "P_STEP"
    OWNER = "OWNER"
    ANSWERABLE = "ANSWERABLE"


@dataclass(frozen=True)
class OwnerOnlyClass:
    """One category of question that only the repository owner can answer."""

    kind: str
    description: str
    source_path: str
    quote: str


OWNER_ONLY_CLASSES: Final[tuple[OwnerOnlyClass, ...]] = (
    OwnerOnlyClass(
        kind="merges",
        description="Merging pull requests or granting merge authority.",
        source_path="AGENTS.md:21",
        quote="**Only a person** merges pull requests",
    ),
    OwnerOnlyClass(
        kind="secrets",
        description="Creating, rotating, or configuring secrets and credentials.",
        source_path="AGENTS.md:21",
        quote="changes secrets, repository settings and hardware",
    ),
    OwnerOnlyClass(
        kind="repository settings",
        description="Modifying repository or branch-protection settings.",
        source_path="AGENTS.md:21",
        quote="changes secrets, repository settings and hardware",
    ),
    OwnerOnlyClass(
        kind="hardware",
        description="Purchasing, wiring, or provisioning physical hardware.",
        source_path="AGENTS.md:21",
        quote="changes secrets, repository settings and hardware",
    ),
    OwnerOnlyClass(
        kind="hosts",
        description="Assigning production hosts, cluster hostnames, or host inventory.",
        source_path="CONTRIBUTING.md",
        quote=(
            "Ask the owner only a question that only the owner can answer: "
            "a merge, a secret, a setting, a host or a release."
        ),
    ),
    OwnerOnlyClass(
        kind="releases",
        description="Changing the release workflow or triggering a release.",
        source_path="docs/adr/0013-releases-use-release-please-as-it-ships-and-agents-stay-out.md",
        quote=(
            "On 2026-10-23 the owner decided to keep agents as far from the release workflow "
            "as possible, because open tools already do it well."
        ),
    ),
    OwnerOnlyClass(
        kind="spend caps",
        description="Approving token, cost, or spend caps and billing limits.",
        source_path="docs/adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md",
        quote="Mode `on` needs the spend decision of the owner on tracker #5014",
    ),
    OwnerOnlyClass(
        kind="thresholds",
        description="Lowering a coverage, lint, or quality gate threshold.",
        source_path="AGENTS.md:11",
        quote="Never lower a threshold unless the owner allows it",
    ),
    OwnerOnlyClass(
        kind="private data",
        description="Handling internal hostnames, private addresses, or private data.",
        source_path="AGENTS.md:16",
        quote="Keep private data out of the repository.",
    ),
)

_OWNER_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    (
        "thresholds",
        re.compile(
            r"\b(?:lower|reduce|relax|drop|raise)\b.*\b(?:threshold|ratchet|coverage|gate)\b"
            r"|\b(?:branch|line|test)\s+coverage\s+threshold\b",
            re.IGNORECASE,
        ),
    ),
    (
        "merges",
        re.compile(
            r"\b(?:merge\s+(?:the\s+|this\s+)?pull\s+request|auto[- ]?merge|who\s+merges)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "secrets",
        re.compile(
            r"\b(?:secret|credentials?|api\s+key|signing\s+key|token\s+value|rotate\s+key)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "repository settings",
        re.compile(
            r"\b(?:repository\s+settings?|repo\s+settings?|branch\s+protection|ruleset)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "hardware",
        re.compile(
            r"\b(?:hardware|physical\s+node|gpu\s+node|bare[- ]metal|machine\s+spec)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "spend caps",
        re.compile(
            r"\b(?:spend\s+cap|spend\s+limit|budget\s+cap|cost\s+limit|spending\s+limit)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "private data",
        re.compile(
            r"\b(?:private\s+data|internal\s+hostname|private\s+ip|private\s+address)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "releases",
        re.compile(
            r"\b(?:release-now|cut\s+a\s+release|trigger\s+(?:a\s+)?release|release\s+workflow)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "hosts",
        re.compile(
            r"\b(?:assign\s+host|ssh\s+host|host\s+inventory|production\s+host|which\s+cluster\s+host)\b",
            re.IGNORECASE,
        ),
    ),
)
_FORM_RE: Final = re.compile(
    r"\b(?:section\s+Proposed\s+design|in\s+the\s+section\s+|heading\s+form|"
    r"Acceptance\s+Criteria\s+section|Open\s+questions\s+in\s+the\s+section|"
    r"issue\s+form|template\s+section)\b",
    re.IGNORECASE,
)
_WAIT_RE: Final = re.compile(
    r"\b(?:wait\s+(?:after|until|for)\b|after\s+#\d+\s+merges\b|once\s+#\d+\s+merges\b)",
    re.IGNORECASE,
)
_P_STEP_RE: Final = re.compile(
    r"\b(?:pending\s+(?:a\s+)?person|after\s+the\s+merge\s*:)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ExtractedQuestion:
    """One extracted open question paired with its source slot."""

    source: str
    text: str


@dataclass(frozen=True)
class ClassifiedQuestion:
    """An extracted question tagged with its rule-chain class."""

    source: str
    text: str
    question_class: QuestionClass
    wake_at: str | None = None
    owner_class: str | None = None


@dataclass(frozen=True)
class OwnerDecision:
    """One dated owner decision indexed from ADR 0038 or an owner comment."""

    source: str
    date: str
    quote: str


@dataclass(frozen=True)
class ResolvedItemPlan:
    """Classification output for a single roadmap item."""

    number: int
    title: str
    causes: tuple[str, ...]
    questions: tuple[ClassifiedQuestion, ...]
    skipped_reason: str | None = None


@dataclass(frozen=True)
class ResolveResult:
    """Outcome of `run_resolve` or `dry_run_resolve`."""

    processed: int
    skipped: int
    items: tuple[ResolvedItemPlan, ...] = ()
    dry_run: bool = False
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _has_trusted_comment_question(comments: Sequence[IssueComment]) -> bool:
    return any(_extract_comment_questions(comments))


def _detect_causes(item: Item, comments: Sequence[IssueComment]) -> tuple[str, ...]:
    """Return the non-empty list of record/body/comment causes for inspecting `item`."""
    causes: list[str] = []
    record = item.job_record
    next_step = record.get(RefineRecordKey.NEXT_STEP)
    if next_step == "premise":
        causes.append("premise_doubt")
    if record.get(RefineRecordKey.NEEDS_SPLIT) == "true":
        causes.append("poor_fit")
    if next_step == "person":
        causes.append("person_step")
    if record.get(RefineRecordKey.JUDGE) == JudgeVerdict.REFUSED.value:
        causes.append("refused_judge")
    if _extract_pending_person_questions(item.body):
        causes.append("pending_person")
    if record.get(StageRecordKey.PENDING):
        causes.append("stage_pending")
    if _has_trusted_comment_question(comments):
        causes.append("trusted_comment")
    return tuple(causes)


def resolve_input_hash(item: Item, comments: Sequence[IssueComment]) -> str:
    """Stable digest of `item` inputs relevant to question extraction and classification."""
    trusted_comments = [
        {
            "author": comment.author_login or "",
            "created_at": comment.created_at.isoformat(),
            "body": comment.body,
        }
        for comment in comments
        if _is_resolvable_comment(comment)
    ]
    payload = {
        "number": item.number,
        "title": item.title,
        "body": item.body,
        "next_step": item.job_record.get(RefineRecordKey.NEXT_STEP),
        "judge": item.job_record.get(RefineRecordKey.JUDGE),
        "judge_findings": item.job_record.get(RefineRecordKey.JUDGE_FINDINGS),
        "needs_split": item.job_record.get(RefineRecordKey.NEEDS_SPLIT),
        "stage_pending": item.job_record.get(StageRecordKey.PENDING),
        "comments": trusted_comments,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _is_within_cooldown(item: Item, now: datetime) -> bool:
    if item.updated_at is not None and (now - item.updated_at) < _COOLDOWN:
        return True
    commented_at = _parse_iso_datetime(item.job_record.get(ResolveRecordKey.COMMENTED_AT))
    if commented_at is not None and (now - commented_at) < _COOLDOWN:
        return True
    refine_read_at = _parse_iso_datetime(item.job_record.get(RefineRecordKey.READ_AT))
    return refine_read_at is not None and (now - refine_read_at) < _REFINE_RECENT_WINDOW


def _is_eligible_item(item: Item, comments: Sequence[IssueComment], now: datetime) -> bool:
    if item.state is not GitHubState.OPEN:
        return False
    if item.status in {CONST_ROADMAP_STATUS_BLOCKED, CONST_ROADMAP_STATUS_IN_PROGRESS}:
        return False
    if item.owner == CONST_ROADMAP_OWNER_AGENT or "owner/agent" in item.labels:
        return False
    if not is_trusted(item) or item.is_tracker:
        return False
    if CONSOLIDATE_SECTION_START in item.body:
        return False
    if _is_within_cooldown(item, now):
        return False
    if item.job_record.get(ResolveRecordKey.INPUT_HASH) == resolve_input_hash(item, comments):
        return False
    return bool(_detect_causes(item, comments))


def _blocked_counts_by_item(store: RoadmapStore) -> dict[int, int]:
    counts: dict[int, int] = {}
    for issue in store.issues():
        if issue.state is not GitHubState.OPEN or issue.blocked_by <= 0:
            continue
        for blocker in store.blocked_by(issue.number):
            counts[blocker] = counts.get(blocker, 0) + 1
    return counts


def _candidate_sort_key(
    item: Item, blocked_counts: dict[int, int], now: datetime
) -> tuple[int, int, float, int]:
    priority_rank = _PRIORITY_ORDER.get(item.priority or "", 99)
    blocked_count = blocked_counts.get(item.number, 0)
    updated_at = item.updated_at or now
    # Longer wait (older updated_at) goes first within identical priority and blocked count.
    return (priority_rank, -blocked_count, updated_at.timestamp(), item.number)


def select_resolve_candidates(
    store: RoadmapStore,
    *,
    item_number: int | None = None,
    limit: int | None = None,
    now: datetime | None = None,
) -> list[Item]:
    """Select and order open items eligible for `resolve` (#4805)."""
    current = now or datetime.now(UTC)
    if item_number is not None:
        item = store.item(item_number)
        if item is None or item.state is not GitHubState.OPEN or not is_trusted(item):
            return []
        return [item]
    candidates: list[Item] = []
    for item in store.items():
        if item.state is not GitHubState.OPEN:
            continue
        comments = store.comments_on(item.number)
        if _is_eligible_item(item, comments, current):
            candidates.append(item)
    blocked_counts = _blocked_counts_by_item(store)
    candidates.sort(key=lambda entry: _candidate_sort_key(entry, blocked_counts, current))
    return candidates[:limit] if limit is not None else candidates


def _extract_pending_person_questions(body: str) -> list[str]:
    persons_text, _ = extract_section_and_outside(body)
    found: list[str] = []
    for line in persons_text.splitlines():
        matched = _PENDING_PERSON_LINE_RE.match(line)
        if not matched:
            continue
        text = " ".join(matched.group(1).split())
        if _P_STEP_RE.search(text):
            found.append(text)
    return found


def _extract_stage_pending_question(raw: str | None) -> str | None:
    if not raw:
        return None
    stripped = raw.strip()
    if not stripped:
        return None
    try:
        loaded = json.loads(stripped)
    except json.JSONDecodeError:
        return stripped
    if isinstance(loaded, dict) and loaded.get("branch"):
        return f"Staged branch handoff pending review: {loaded['branch']}"
    return stripped


def _is_resolvable_comment(comment: IssueComment) -> bool:
    if comment.on_pull_request:
        return False
    if any(marker in comment.body for marker in CONST_ROADMAP_JOB_COMMENT_MARKERS):
        return False
    return is_trusted(comment)


def _extract_comment_questions(comments: Sequence[IssueComment]) -> list[str]:
    extracted: list[str] = []
    for comment in comments:
        if not _is_resolvable_comment(comment):
            continue
        text = " ".join(comment.body.split())
        if "?" in text:
            extracted.append(text)
    return extracted


def extract_questions(item: Item, comments: Sequence[IssueComment]) -> list[ExtractedQuestion]:
    """Deterministically extract open questions from the 5 trusted sources on `item`."""
    extracted: list[ExtractedQuestion] = []
    for question in body_questions(item.body):
        extracted.append(ExtractedQuestion(source="key_questions", text=question))
    for pending in _extract_pending_person_questions(item.body):
        extracted.append(ExtractedQuestion(source="pending_person", text=pending))
    findings = (item.job_record.get(RefineRecordKey.JUDGE_FINDINGS) or "").strip()
    if findings:
        extracted.append(ExtractedQuestion(source="judge_findings", text=findings))
    stage_text = _extract_stage_pending_question(item.job_record.get(StageRecordKey.PENDING))
    if stage_text:
        extracted.append(ExtractedQuestion(source="stage_pending", text=stage_text))
    for comment_text in _extract_comment_questions(comments):
        extracted.append(ExtractedQuestion(source="comment", text=comment_text))
    return extracted


def _extract_wake_at(text: str) -> str | None:
    date_match = _ISO_DATE_RE.search(text)
    if date_match:
        return date_match.group(1)
    issue_match = re.search(r"#(\d+)", text)
    return f"issue #{issue_match.group(1)}" if issue_match else "after dependency closes"


def _matching_owner_class(text: str) -> str | None:
    for kind, pattern in _OWNER_PATTERNS:
        if pattern.search(text):
            return kind
    return None


def classify_question(text: str, *, source: str = "key_questions") -> ClassifiedQuestion:
    """Classify one extracted question through the 5-step rule chain."""
    normalized = " ".join(text.split())
    if _FORM_RE.search(normalized):
        return ClassifiedQuestion(source=source, text=normalized, question_class=QuestionClass.FORM)
    if _WAIT_RE.search(normalized):
        return ClassifiedQuestion(
            source=source,
            text=normalized,
            question_class=QuestionClass.WAIT,
            wake_at=_extract_wake_at(normalized),
        )
    if source == "pending_person" or _P_STEP_RE.search(normalized):
        return ClassifiedQuestion(
            source=source, text=normalized, question_class=QuestionClass.P_STEP
        )
    owner_class = _matching_owner_class(normalized)
    if owner_class is not None:
        return ClassifiedQuestion(
            source=source,
            text=normalized,
            question_class=QuestionClass.OWNER,
            owner_class=owner_class,
        )
    return ClassifiedQuestion(
        source=source, text=normalized, question_class=QuestionClass.ANSWERABLE
    )


def _read_adr_0038_decisions(adr_path: Path) -> list[OwnerDecision]:
    if not adr_path.is_file():
        return []
    text = adr_path.read_text(encoding="utf-8")
    rel_source = "docs/adr/0038-owner-decisions-on-what-agents-may-do.md"
    decisions: list[OwnerDecision] = []
    for match in _ADR_DECISION_RE.finditer(text):
        title = match.group(1).strip()
        date_str = match.group(2).strip()
        body = match.group(3).strip()
        limit = (match.group(4) or "").strip()
        anchor = title.lower().replace(" ", "-")
        summary = f"{body} Limit: {limit}" if limit else body
        decisions.append(
            OwnerDecision(
                source=f"{rel_source}#{anchor}",
                date=date_str,
                quote=f"{title}: {' '.join(summary.split())}",
            )
        )
    return decisions


def _default_adr_0038() -> Path:
    """Resolve the ADR 0038 path from the active repository root, falling back to package layout."""
    repo_candidate = find_repo_root() / _ADR_0038_RELATIVE
    if repo_candidate.is_file():
        return repo_candidate
    return _DEFAULT_ADR_0038


def read_owner_decisions(
    *,
    comments: Sequence[IssueComment] = (),
    adr_path: Path | None = None,
) -> list[OwnerDecision]:
    """Read dated owner decisions from ADR 0038 followed by explicit owner-decision comments."""
    decisions = _read_adr_0038_decisions(adr_path or _default_adr_0038())
    for comment in comments:
        if any(marker in comment.body for marker in CONST_ROADMAP_JOB_COMMENT_MARKERS):
            continue
        if (comment.author_association or "").upper() != "OWNER":
            continue
        for match in _OWNER_COMMENT_DECISION_RE.finditer(comment.body):
            decisions.append(
                OwnerDecision(
                    source="comment",
                    date=match.group(1),
                    quote=" ".join(match.group(2).split()),
                )
            )
    return decisions


def _render_resolve_comment(item: Item, classified: Sequence[ClassifiedQuestion]) -> str:
    lines = [
        CONST_ROADMAP_RESOLVE_COMMENT_MARKER,
        f"Question resolution summary for #{item.number}:",
        "",
    ]
    for entry in classified:
        extra = ""
        if entry.wake_at:
            extra = f" (wake_at={entry.wake_at})"
        elif entry.owner_class:
            extra = f" (owner_class={entry.owner_class})"
        lines.append(f"- [{entry.question_class.value}] ({entry.source}){extra}: {entry.text}")
    return "\n".join(lines)


def _serialized_classes(
    classified: Sequence[ClassifiedQuestion], target_classes: Iterable[QuestionClass]
) -> str:
    wanted = set(target_classes)
    payload = [
        {
            "source": q.source,
            "class": q.question_class.value,
            "text": q.text,
            "wake_at": q.wake_at,
            "owner_class": q.owner_class,
        }
        for q in classified
        if q.question_class in wanted
    ]
    return json.dumps(payload, sort_keys=True, ensure_ascii=True)


def _has_existing_resolve_comment(comments: Sequence[IssueComment], expected_body: str) -> bool:
    return any(
        CONST_ROADMAP_RESOLVE_COMMENT_MARKER in comment.body
        and comment.body.strip() == expected_body.strip()
        for comment in comments
    )


def _apply_item_resolve(
    store: RoadmapStore,
    item: Item,
    comments: Sequence[IssueComment],
    classified: Sequence[ClassifiedQuestion],
    digest: str,
    now: datetime,
) -> None:
    answers_json = _serialized_classes(
        classified,
        (
            QuestionClass.ANSWERABLE,
            QuestionClass.FORM,
            QuestionClass.WAIT,
            QuestionClass.P_STEP,
        ),
    )
    owner_json = _serialized_classes(classified, (QuestionClass.OWNER,))
    if (
        item.job_record.get(ResolveRecordKey.ANSWERS) != answers_json
        or item.job_record.get(ResolveRecordKey.OWNER_ASKED) != owner_json
    ):
        store.set_marks(
            item,
            {
                ResolveRecordKey.ANSWERS: answers_json,
                ResolveRecordKey.OWNER_ASKED: owner_json,
            },
        )
    comment_body = _render_resolve_comment(item, classified)
    if not _has_existing_resolve_comment(comments, comment_body):
        store.comment(item.number, comment_body)
    store.set_marks(
        item,
        {
            ResolveRecordKey.INPUT_HASH: digest,
            ResolveRecordKey.COMMENTED_AT: now.isoformat(),
            ResolveRecordKey.FAILED_REASON: None,
        },
    )


def render_resolve_plan(result: ResolveResult) -> str:
    """Format a human-readable summary of `result` for CLI output."""
    if not result.items:
        return "No items eligible for resolve."
    lines: list[str] = []
    for entry in result.items:
        lines.append(f"#{entry.number} {entry.title}")
        for q in entry.questions:
            lines.append(f"  - [{q.question_class.value}] ({q.source}): {q.text}")
    return "\n".join(lines)


def dry_run_resolve(
    repo: str,
    *,
    item: int | None = None,
    limit: int | None = None,
) -> ResolveResult:
    """Build the planned GitHub request sequence for `devops roadmap resolve --dry-run`."""
    reads, writes = resolve_requests(repo, item=item, limit=limit)
    return ResolveResult(
        processed=0,
        skipped=0,
        dry_run=True,
        requests=reads,
        write_requests=writes,
    )


def run_resolve(
    store: RoadmapStore,
    *,
    repo: str,
    item_number: int | None = None,
    limit: int | None = None,
    plan_only: bool = False,
    now: datetime | None = None,
) -> ResolveResult:
    """Find, extract, classify, and record open questions on eligible items of `repo`."""
    del repo
    current_now = now or datetime.now(UTC)
    candidates = select_resolve_candidates(
        store,
        item_number=item_number,
        limit=limit,
        now=current_now,
    )
    planned: list[ResolvedItemPlan] = []
    processed = 0
    skipped = 0
    for candidate in candidates:
        comments = store.comments_on(candidate.number)
        digest = resolve_input_hash(candidate, comments)
        if candidate.job_record.get(ResolveRecordKey.INPUT_HASH) == digest:
            skipped += 1
            continue
        causes = _detect_causes(candidate, comments)
        extracted = extract_questions(candidate, comments)
        classified = tuple(classify_question(q.text, source=q.source) for q in extracted)
        planned.append(
            ResolvedItemPlan(
                number=candidate.number,
                title=candidate.title,
                causes=causes,
                questions=classified,
            )
        )
        if not plan_only:
            _apply_item_resolve(store, candidate, comments, classified, digest, current_now)
            processed += 1
    return ResolveResult(processed=processed, skipped=skipped, items=tuple(planned))


__all__ = [
    "ALLOWED_OWNER_CLASS_SOURCES",
    "OWNER_ONLY_CLASSES",
    "ClassifiedQuestion",
    "ExtractedQuestion",
    "OwnerDecision",
    "OwnerOnlyClass",
    "QuestionClass",
    "ResolveResult",
    "ResolvedItemPlan",
    "classify_question",
    "dry_run_resolve",
    "extract_questions",
    "read_owner_decisions",
    "render_resolve_plan",
    "resolve_input_hash",
    "run_resolve",
    "select_resolve_candidates",
]
