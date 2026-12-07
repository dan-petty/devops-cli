"""`devops roadmap resolve`: find, classify and answer open questions on trusted items (#4805).

Reads open trusted items across five deterministic sources (`key_questions`, `pending_person`,
`judge_findings`, `stage_pending`, and trusted `comment`s), classifies each question through a
deterministic rule chain (`FORM`, `WAIT`, `P_STEP`, `OWNER`, `ANSWERABLE`), builds an index of
recorded owner decisions from `SECURITY.md` and `AGENTS.md`, plus dated owner comments, and records results resumably.
The answer step of `resolve_answer` answers each question with a verified source, or frames it
for the owner (#4808).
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
    CONST_APP_NAME,
    CONST_PROJECT_CONFIG_FILENAME,
    CONST_ROADMAP_CRITICAL_PRIORITY,
    CONST_ROADMAP_OWNER_AGENT,
    CONST_ROADMAP_P0_PRIORITY,
    CONST_ROADMAP_P1_PRIORITY,
    CONST_ROADMAP_P2_PRIORITY,
    CONST_ROADMAP_P3_PRIORITY,
    CONST_ROADMAP_STATUS_BLOCKED,
    CONST_ROADMAP_STATUS_IN_PROGRESS,
)
from devops_cli.config.defaults import DEFAULT_ROADMAP_RESOLVE_MAX_QUESTIONS
from devops_cli.core.repo import find_repo_root
from devops_cli.dry_run import PlannedRequest
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import extract_section_and_outside
from devops_cli.roadmap.consolidate_apply import CONSOLIDATE_SECTION_START
from devops_cli.roadmap.refine.refine import body_questions
from devops_cli.roadmap.request_plan import resolve_requests
from devops_cli.roadmap.stores.comment_registry import is_registered_job_comment
from devops_cli.roadmap.stores.store import (
    CommentJob,
    CommentKind,
    CommentTarget,
    GitHubState,
    IssueComment,
    Item,
    JobComment,
    JudgeVerdict,
    RefineRecordKey,
    ResolveRecordKey,
    RoadmapStore,
    StageRecordKey,
)
from devops_cli.roadmap.trust import is_trusted

if TYPE_CHECKING:
    from devops_cli.roadmap.decision_point import ResolverChain
    from devops_cli.roadmap.resolve_answer import Answerer, ItemAnswers, SourceReader
    from devops_cli.roadmap.resolve_question_class import QuestionClassCase

_SECURITY_RELATIVE: Final[Path] = Path("SECURITY.md")
_AGENTS_RELATIVE: Final[Path] = Path("AGENTS.md")
_PACKAGE_ROOT: Final[Path] = Path(__file__).resolve().parents[3]
_COOLDOWN: Final[timedelta] = timedelta(hours=24)
_REFINE_RECENT_WINDOW: Final[timedelta] = timedelta(hours=1)
_PENDING_PERSON_LINE_RE: Final = re.compile(
    r"^\s*[-*]\s+\[\s\]\s+(.+)$",
)
_ISO_DATE_RE: Final = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_BOLD_RE: Final = re.compile(r"\*\*([^*]+)\*\*")
_OWNER_COMMENT_DECISION_RE: Final = re.compile(
    r'Owner\s+decision\s+(20\d{2}-\d{2}-\d{2})\s*:\s*["“](.+?)["”]',
    re.IGNORECASE,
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
        "docs/adr/0050-release-please-drafts-and-auto-merges-releases.md",
        "docs/adr/0048-job-limits-are-settings-with-soft-caps-and-hard-ceilings.md",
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
        quote="**Only a person** merges a pull request outside homelab",
    ),
    OwnerOnlyClass(
        kind="secret values",
        description=(
            "Typing or reading the value of a secret that an agent would see, or replacing a "
            "credential that someone printed, pasted or committed."
        ),
        source_path="AGENTS.md:21",
        quote="sees a secret value",
    ),
    OwnerOnlyClass(
        kind="hardware",
        description="Purchasing, wiring, or provisioning physical hardware.",
        source_path="AGENTS.md:21",
        quote="works on hardware",
    ),
    OwnerOnlyClass(
        kind="config edits",
        description="Editing the devops-cli user configuration file config.yaml.",
        source_path="CONTRIBUTING.md",
        quote=(
            "Ask the owner only a question that only the owner can answer: "
            "a merge, a secret value, hardware, a release or an edit of the devops-cli user "
            "configuration file `config.yaml`."
        ),
    ),
    OwnerOnlyClass(
        kind="releases",
        description="Changing the release workflow or triggering a release.",
        source_path="docs/adr/0050-release-please-drafts-and-auto-merges-releases.md",
        quote=(
            "Agents change the release workflow only through ordinary pull requests, "
            "and never merge releases"
        ),
    ),
    OwnerOnlyClass(
        kind="spend caps",
        description="Approving token, cost, or spend caps and billing limits.",
        source_path="docs/adr/0048-job-limits-are-settings-with-soft-caps-and-hard-ceilings.md",
        quote="A change of a USD ceiling is a pull request that gives the spend for each success",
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

_USER_CONFIG_HOME_DIR: Final[str] = f".config/{CONST_APP_NAME}"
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
    # A rotation that seals a value no agent sees is an agent step (SECURITY.md, Agent Steps):
    # only a value that an agent would see, or a credential that someone exposed, stays here.
    (
        "secret values",
        re.compile(
            r"\b(?:(?:secret|token|key|credential)\s+values?"
            r"|values?\s+of\s+(?:the\s+|a\s+)?(?:secret|token|credential|(?:api\s+|signing\s+)?key)"
            r"|(?:exposed|leaked|printed|pasted|committed)\s+(?:secret|token|credential|key)s?)\b",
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
            r"\b(?:spend\s+cap|spend\s+limit|budget\s+cap|cost\s+limit|spending\s+limit"
            r"|(?:approv\w*|accept\w*|allow\w*|set\w*)[^.?!]*\b(?:spend|budget|cost\s+rise"
            r"|paid\s+(?:comparison\s+)?run)"
            r"|(?:model|cloud)\s+spend|paid\s+(?:comparison\s+)?run|cost\s+rise)\b",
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
        "config edits",
        re.compile(
            rf"\b(?:add|adds|change|changes|edit|edits|set|sets)\b[^.?!]*"
            rf"(?<![\w/\\.-])(?:(?:~/)?{re.escape(_USER_CONFIG_HOME_DIR)}/)?"
            rf"{re.escape(CONST_PROJECT_CONFIG_FILENAME)}\b",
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
    """One owner decision indexed from SECURITY.md, AGENTS.md, or an owner comment."""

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
    answers: ItemAnswers | None = None


@dataclass(frozen=True)
class ResolveResult:
    """Outcome of `run_resolve` or `dry_run_resolve`. `stopped` names why the run ended before
    its last item (`spend_cap`), and `useful_share` is the useful share of the answered items that
    the run measured, None when it measured none (#4808)."""

    processed: int
    skipped: int
    items: tuple[ResolvedItemPlan, ...] = ()
    dry_run: bool = False
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()
    stopped: str | None = None
    useful_share: float | None = None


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
    if is_registered_job_comment(comment.body):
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


def owner_class_of(text: str) -> str | None:
    """The owner-only class that `text` names, or None: a step that only a person does."""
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
    owner_class = owner_class_of(normalized)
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


def _markdown_section(text: str, heading: str) -> str | None:
    """Return the body under Markdown heading `## <heading>` up to the next level-2 heading."""
    match = re.search(rf"^##\s+{re.escape(heading)}\s*$", text, re.MULTILINE)
    if match is None:
        return None
    rest = text[match.end() :]
    next_heading = re.search(r"^##\s+", rest, re.MULTILINE)
    return rest[: next_heading.start()] if next_heading is not None else rest


def _strip_bold(text: str) -> str:
    """Unwrap Markdown `**...**` bold markers and collapse runs of whitespace."""
    return " ".join(_BOLD_RE.sub(r"\1", text).split())


def _read_agent_steps_decisions(security_path: Path) -> list[OwnerDecision]:
    """Index the lead rule and bullets under `## Agent Steps` of `SECURITY.md` (#8545)."""
    if not security_path.is_file():
        return []
    section = _markdown_section(security_path.read_text(encoding="utf-8"), "Agent Steps")
    if section is None:
        return []
    source = "SECURITY.md#agent-steps"
    date_match = _ISO_DATE_RE.search(section)
    section_date = date_match.group(1) if date_match is not None else ""
    first_bullet = re.search(r"(?m)^\s*[-*]\s+", section)
    lead_raw = section if first_bullet is None else section[: first_bullet.start()]
    decisions: list[OwnerDecision] = []
    if lead_text := _strip_bold(lead_raw):
        decisions.append(OwnerDecision(source=source, date=section_date, quote=lead_text))
    if first_bullet is None:
        return decisions
    bullets_block = section[first_bullet.start() :]
    for raw_bullet in re.split(r"(?m)^\s*[-*]\s+", bullets_block):
        if bullet_text := _strip_bold(raw_bullet):
            decisions.append(OwnerDecision(source=source, date=section_date, quote=bullet_text))
    return decisions


def _read_agents_only_person_decision(agents_path: Path) -> list[OwnerDecision]:
    """Index the `Only a person` paragraph under `## Rules for every task` of `AGENTS.md`."""
    if not agents_path.is_file():
        return []
    section = _markdown_section(agents_path.read_text(encoding="utf-8"), "Rules for every task")
    if section is None:
        return []
    for paragraph in re.split(r"\n\s*\n", section):
        normalized = _strip_bold(paragraph)
        if normalized.startswith("Only a person"):
            return [
                OwnerDecision(
                    source="AGENTS.md#rules-for-every-task",
                    date="",
                    quote=normalized,
                )
            ]
    return []


def _resolve_repo_doc(relative: Path) -> Path:
    """Resolve a repository Markdown file from `find_repo_root()`, falling back to `_PACKAGE_ROOT`."""
    repo_candidate = find_repo_root() / relative
    if repo_candidate.is_file():
        return repo_candidate
    return _PACKAGE_ROOT / relative


def read_owner_decisions(
    *,
    comments: Sequence[IssueComment] = (),
    security_path: Path | None = None,
    agents_path: Path | None = None,
) -> list[OwnerDecision]:
    """Read owner decisions from `SECURITY.md` (`Agent Steps`) and `AGENTS.md` (`Only a person`),
    followed by explicit owner-decision comments."""
    decisions = _read_agent_steps_decisions(security_path or _resolve_repo_doc(_SECURITY_RELATIVE))
    decisions.extend(
        _read_agents_only_person_decision(agents_path or _resolve_repo_doc(_AGENTS_RELATIVE))
    )
    for comment in comments:
        if is_registered_job_comment(comment.body):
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


def _answers_records(answers: ItemAnswers) -> tuple[str, str]:
    """The `resolve.answers` and `resolve.owner_asked` marks of `answers`."""
    entries = [entry.record() for entry in answers.entries]
    owner = [e for e in entries if e["class"] == QuestionClass.OWNER.value]
    others = [e for e in entries if e["class"] != QuestionClass.OWNER.value]
    return (
        json.dumps(others, sort_keys=True, ensure_ascii=True),
        json.dumps(owner, sort_keys=True, ensure_ascii=True),
    )


def _apply_item_resolve(
    store: RoadmapStore,
    item: Item,
    comments: Sequence[IssueComment],
    answers: ItemAnswers,
    digest: str,
    now: datetime,
) -> None:
    """Record the answers of `item`, post one comment when its answers hash changed, then record
    the input hash. Each write reads its marker first, so a run that stopped after any write
    writes nothing twice (ADR 0047, rule 4)."""
    from devops_cli.roadmap.resolve_answer import (
        emit_answer_counts,
        last_answers_hash,
        render_answers_comment,
    )

    answers_json, owner_json = _answers_records(answers)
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
    answers_hash = answers.answers_hash
    marks: dict[ResolveRecordKey, str | None] = {
        ResolveRecordKey.INPUT_HASH: digest,
        ResolveRecordKey.COMMENTED_AT: now.isoformat(),
        ResolveRecordKey.FAILED_REASON: None,
    }
    if (
        last_answers_hash(comments) != answers_hash
        and store.job_comment(
            CommentTarget.issue(item.number),
            JobComment(
                job=CommentJob.RESOLVE,
                key=f"resolve-{item.number}",
                kind=CommentKind.EVENT,
                body=render_answers_comment(item, answers),
                facts={"answers_hash": answers_hash},
            ),
        ).posted
    ):
        # A repeat that the store refuses (#4793) posts nothing, so it counts nothing.
        emit_answer_counts(answers)
    if item.job_record.get(ResolveRecordKey.ANSWERS_HASH) != answers_hash:
        # The useful share counts only an item with a kept answer, from the time of its answers.
        marks |= {
            ResolveRecordKey.ANSWERS_HASH: answers_hash,
            ResolveRecordKey.ANSWERED_AT: now.isoformat() if answers.answered else None,
            ResolveRecordKey.USEFUL: None,
        }
    store.set_marks(item, marks)


def render_resolve_plan(result: ResolveResult) -> str:
    """Format a human-readable summary of `result` for CLI output."""
    if not result.items:
        return "No items eligible for resolve."
    lines: list[str] = []
    for entry in result.items:
        lines.append(f"#{entry.number} {entry.title}")
        if entry.answers is None or entry.answers.stopped:
            lines.extend(
                f"  - [{q.question_class.value}] ({q.source}): {q.text}" for q in entry.questions
            )
            continue
        for answer in entry.answers.entries:
            q = answer.question
            lines.append(f"  - [{answer.label_class}] {answer.result.value} ({q.source}): {q.text}")
            if answer.answer:
                cited = ", ".join(source.ref for source in answer.sources)
                lines.append(f"    {answer.answer}" + (f" [{cited}]" if cited else ""))
    texts = MESSAGES.roadmap
    if result.useful_share is not None:
        lines.append(texts.resolve_useful_share.format(share=result.useful_share))
    if result.stopped:
        lines.append(texts.resolve_stopped.format(reason=result.stopped))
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
    answerer: Answerer,
    reader: SourceReader,
    item_number: int | None = None,
    limit: int | None = None,
    plan_only: bool = False,
    now: datetime | None = None,
    max_questions: int = DEFAULT_ROADMAP_RESOLVE_MAX_QUESTIONS,
    question_chain: ResolverChain[QuestionClassCase] | None = None,
) -> ResolveResult:
    """Find, classify and answer open questions on eligible items of `repo`, and record them. Each
    item gets answers for at most `max_questions` questions. A run
    that reaches its spend cap stops before the next item, with `stopped="spend_cap"`. An item
    whose answer run stopped gets the mark `resolve.failed_reason` and no input hash, so a later
    run tries it again."""
    from devops_cli.roadmap.resolve_answer import SpendCapReachedError, answer_item
    from devops_cli.roadmap.resolve_measure import measure_useful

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
    stopped: str | None = None
    for candidate in candidates:
        comments = store.comments_on(candidate.number)
        digest = resolve_input_hash(candidate, comments)
        if candidate.job_record.get(ResolveRecordKey.INPUT_HASH) == digest:
            skipped += 1
            continue
        causes = _detect_causes(candidate, comments)
        extracted = extract_questions(candidate, comments)
        classified = tuple(classify_question(q.text, source=q.source) for q in extracted)
        try:
            answers = answer_item(
                candidate,
                classified,
                answerer=answerer,
                reader=reader,
                max_questions=max_questions,
                question_chain=question_chain,
            )
        except SpendCapReachedError:
            stopped = "spend_cap"
            break
        planned.append(
            ResolvedItemPlan(
                number=candidate.number,
                title=candidate.title,
                causes=causes,
                questions=classified,
                answers=answers,
            )
        )
        if answers.stopped:
            skipped += 1
            if not plan_only:
                store.set_marks(candidate, {ResolveRecordKey.FAILED_REASON: "answer_run_stopped"})
            continue
        if not plan_only:
            _apply_item_resolve(store, candidate, comments, answers, digest, current_now)
            processed += 1
    share = measure_useful(store, now=current_now, write=not plan_only)
    return ResolveResult(
        processed=processed,
        skipped=skipped,
        items=tuple(planned),
        stopped=stopped,
        useful_share=share,
    )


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
    "owner_class_of",
    "read_owner_decisions",
    "render_resolve_plan",
    "resolve_input_hash",
    "run_resolve",
    "select_resolve_candidates",
]
