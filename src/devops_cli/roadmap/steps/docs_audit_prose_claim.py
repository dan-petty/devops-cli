"""Decision point `docs.prose_claim` and weekly rotating window for prose-only claims (#8648)."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic_ai.models.decision import NoulQuestion

from devops_cli.config.commands import BIN_GIT
from devops_cli.config.constants import CONST_BINARY_EXTENSIONS
from devops_cli.config.settings import Settings, load_settings
from devops_cli.core.process import run_subprocess
from devops_cli.roadmap.decision_point import (
    DecisionPoint,
    Mode,
    Registry,
    chain_of,
)
from devops_cli.roadmap.decision_step import Band
from devops_cli.roadmap.finding_issues import (
    FindingCategory,
    FindingEntry,
    FindingIssueGroup,
    FindingKind,
)

if TYPE_CHECKING:
    from devops_cli.roadmap.steps.docs_audit_claims import _ClaimDocument

logger = logging.getLogger(__name__)

POINT_NAME: Final[str] = "docs.prose_claim"
CUTS_FILE: Final[Path] = Path(__file__).with_name("docs_audit_prose_claim_cuts.json")
QUESTION: Final[str] = "missing_implementation"
_PROSE_CLAIM_CHECK: Final[str] = "prose-claim"
_INSTRUCTIONS: Final[str] = (
    "Does the repository lack the behavior stated by this prose-only documentation claim, "
    "given the extracted code evidence?"
)
_MAX_CLAIM_CHARS: Final[int] = 400
_MAX_CODE_EVIDENCE_CHARS: Final[int] = 1200
_MAX_CODE_EVIDENCE_LINES: Final[int] = 12
_MAX_TERMS: Final[int] = 6
_ISO_WEEK_EPOCH: Final[date] = date(1970, 1, 5)  # Monday of ISO week 1970-W02

_FRONT_MATTER_RE: Final[re.Pattern[str]] = re.compile(r"\A---\s*\n.*?\n---(?:\s*\n|\Z)", re.DOTALL)
_REQUIREMENT_HEADING_RE: Final[re.Pattern[str]] = re.compile(r"^\s*###\s+Requirement:\s*(.+?)\s*$")
_FENCE_RE: Final[re.Pattern[str]] = re.compile(r"^\s*(`{3,}|~{3,})")
_WORD_RE: Final[re.Pattern[str]] = re.compile(r"[A-Za-z][A-Za-z0-9_-]{3,}")
_BULLET_PREFIX_RE: Final[re.Pattern[str]] = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
_TABLE_SEP_RE: Final[re.Pattern[str]] = re.compile(r"^\s*\|?[\s:|-]+\|?\s*$")
_STOP_WORDS: Final[frozenset[str]] = frozenset(
    {
        "about",
        "above",
        "after",
        "against",
        "also",
        "always",
        "been",
        "before",
        "between",
        "both",
        "could",
        "does",
        "during",
        "each",
        "every",
        "first",
        "from",
        "given",
        "have",
        "into",
        "less",
        "more",
        "must",
        "never",
        "none",
        "only",
        "other",
        "shall",
        "should",
        "some",
        "such",
        "than",
        "that",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "under",
        "using",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "will",
        "with",
        "without",
        "would",
    }
)


@dataclass(frozen=True, slots=True)
class ProseClaim:
    """One prose-only documentation claim (holding no inline code span) (#8648)."""

    rel_path: str
    line: int
    text: str
    kind: FindingKind
    category: FindingCategory
    proposed_fix: str
    heading: str = ""


@dataclass(frozen=True, slots=True)
class ProseClaimEvidence:
    """Bounded evidence digest passed to `docs.prose_claim` (#8648)."""

    path: str
    line: int
    claim: str
    code_evidence: str


def _evidence_dict(ev: ProseClaimEvidence) -> dict[str, Any]:
    """Encode a `ProseClaimEvidence` instance into a bounded JSON-ready dictionary."""
    return {
        "path": ev.path,
        "line": ev.line,
        "claim": ev.claim[:_MAX_CLAIM_CHARS],
        "code_evidence": ev.code_evidence[:_MAX_CODE_EVIDENCE_CHARS],
    }


PROSE_CLAIM_POINT: Final[DecisionPoint[ProseClaimEvidence]] = DecisionPoint(
    name=POINT_NAME,
    questions={QUESTION: NoulQuestion(instructions=_INSTRUCTIONS)},
    evidence=_evidence_dict,
    bands={
        Band.CONTINUE: "Claim appears supported or requires no follow-up.",
        Band.REVIEW: "Borderline prose-only claim; record without filing a group.",
        Band.FLAG: "Flag as a possible missing implementation.",
    },
    cuts=CUTS_FILE,
    requires_fit_bar=True,
)


def distinctive_terms(claim_text: str, *, limit: int = _MAX_TERMS) -> tuple[str, ...]:
    """Extract ordered, deduplicated distinctive terms from `claim_text`."""
    terms: list[str] = []
    seen: set[str] = set()
    for match in _WORD_RE.finditer(claim_text):
        word = match.group(0).lower()
        if word in _STOP_WORDS or word in seen:
            continue
        seen.add(word)
        terms.append(word)
        if len(terms) >= limit:
            break
    return tuple(terms)


def _iter_fallback_source_files(clone_dir: Path) -> list[tuple[str, Path]]:
    search_roots = [clone_dir / "src", clone_dir / "k8s"]
    roots = [root for root in search_roots if root.is_dir()] or [clone_dir]
    candidates: list[tuple[str, Path]] = []
    for root in roots:
        for file_path in sorted(root.rglob("*")):
            if not file_path.is_file():
                continue
            rel = file_path.relative_to(clone_dir).as_posix()
            suffix = file_path.suffix.lower()
            if rel.startswith(".") or suffix == ".md" or suffix in CONST_BINARY_EXTENSIONS:
                continue
            candidates.append((rel, file_path))
    return candidates


def _scan_file_for_terms(
    rel: str,
    file_path: Path,
    lowered: Sequence[str],
    matches: list[str],
) -> bool:
    try:
        content = file_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    for line_no, line in enumerate(content.splitlines(), 1):
        line_lower = line.lower()
        if any(term in line_lower for term in lowered):
            matches.append(f"{rel}:{line_no}:{line.strip()[:160]}")
            if len(matches) >= _MAX_CODE_EVIDENCE_LINES:
                return True
    return False


def _python_fallback_grep(clone_dir: Path, terms: Sequence[str]) -> list[str]:
    """Scan non-markdown source files under `clone_dir` when `.git` is unavailable."""
    matches: list[str] = []
    lowered = tuple(term.lower() for term in terms)
    for rel, file_path in _iter_fallback_source_files(clone_dir):
        if _scan_file_for_terms(rel, file_path, lowered, matches):
            return matches
    return matches


def extract_code_evidence(claim_text: str, clone_dir: Path) -> str:
    """Extract capped `git grep` code matches for distinctive terms in `claim_text` (#8648)."""
    terms = distinctive_terms(claim_text)
    if not terms:
        return ""
    lines: list[str] = []
    if (clone_dir / ".git").exists():
        cmd = [BIN_GIT, "grep", "-n", "-I", "-i", "--max-count=3"]
        for term in terms:
            cmd.extend(["-e", term])
        targets = [d for d in ("src", "k8s") if (clone_dir / d).is_dir()]
        if targets:
            cmd.append("--")
            cmd.extend(targets)
        else:
            cmd.extend(["--", ".", ":!*.md"])
        proc = run_subprocess(cmd, cwd=clone_dir, check=False, quiet=True)
        if proc.returncode == 0 and proc.stdout:
            lines = [raw.strip()[:200] for raw in proc.stdout.splitlines() if raw.strip()][
                :_MAX_CODE_EVIDENCE_LINES
            ]
    else:
        lines = _python_fallback_grep(clone_dir, terms)
    return "\n".join(lines)[:_MAX_CODE_EVIDENCE_CHARS]


def build_prose_claim_evidence(claim: ProseClaim, clone_dir: Path) -> ProseClaimEvidence:
    """Construct bounded location, text, and code evidence for `claim` (#8648)."""
    return ProseClaimEvidence(
        path=claim.rel_path,
        line=claim.line,
        claim=claim.text[:_MAX_CLAIM_CHARS],
        code_evidence=extract_code_evidence(claim.text, clone_dir),
    )


def _strip_front_matter(text: str) -> tuple[str, int]:
    """Remove leading YAML front matter and return `(remaining_text, start_line_offset)`."""
    match = _FRONT_MATTER_RE.match(text)
    if match is None:
        return text, 0
    consumed = match.group(0)
    return text[match.end() :], consumed.count("\n")


def _extract_spec_prose_claims(doc: _ClaimDocument, text: str) -> list[ProseClaim]:
    """Extract requirement statement lines holding no inline code span from an OpenSpec file."""
    body, offset = _strip_front_matter(text)
    claims: list[ProseClaim] = []
    in_fence = False
    pending_heading: str | None = None
    for idx, raw_line in enumerate(body.splitlines(), 1):
        line_no = offset + idx
        if _FENCE_RE.match(raw_line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        req_match = _REQUIREMENT_HEADING_RE.match(raw_line)
        if req_match is not None:
            pending_heading = req_match.group(1).strip()
            continue
        if pending_heading is None:
            continue
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            pending_heading = None
            continue
        heading = pending_heading
        pending_heading = None
        if "`" in stripped:
            continue
        if len(stripped.split()) < 4:
            continue
        claims.append(
            ProseClaim(
                rel_path=doc.rel_path,
                line=line_no,
                text=stripped,
                kind=doc.kind,
                category=doc.category,
                proposed_fix=doc.proposed_fix,
                heading=heading,
            )
        )
    return claims


def _extract_doc_prose_claims(doc: _ClaimDocument, text: str) -> list[ProseClaim]:
    """Extract declarative prose lines holding no inline code span from a README, ADR, or guide."""
    body, offset = _strip_front_matter(text)
    claims: list[ProseClaim] = []
    in_fence = False
    for idx, raw_line in enumerate(body.splitlines(), 1):
        line_no = offset + idx
        if _FENCE_RE.match(raw_line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        stripped = raw_line.strip()
        if not stripped or "`" in stripped:
            continue
        if stripped.startswith(("#", ">", "|", "<!--", "![", "---", "***", "___")):
            continue
        if _TABLE_SEP_RE.match(stripped):
            continue
        cleaned = _BULLET_PREFIX_RE.sub("", stripped).strip()
        if len(cleaned.split()) < 4:
            continue
        claims.append(
            ProseClaim(
                rel_path=doc.rel_path,
                line=line_no,
                text=cleaned,
                kind=doc.kind,
                category=doc.category,
                proposed_fix=doc.proposed_fix,
            )
        )
    return claims


def extract_prose_only_claims(claim_docs: Sequence[_ClaimDocument]) -> list[ProseClaim]:
    """Collect prose-only claims from `claim_docs` in path and line order (#8648)."""
    claims: list[ProseClaim] = []
    for doc in sorted(claim_docs, key=lambda item: item.rel_path):
        text = doc.path.read_text(encoding="utf-8", errors="replace")
        if doc.is_spec:
            claims.extend(_extract_spec_prose_claims(doc, text))
        else:
            claims.extend(_extract_doc_prose_claims(doc, text))
    claims.sort(key=lambda item: (item.rel_path, item.line))
    return claims


def iso_week_index(now: datetime | None = None) -> int:
    """Return a contiguous integer ISO-week index (incrementing by 1 each ISO week)."""
    moment = now or datetime.now(UTC)
    return (moment.date() - _ISO_WEEK_EPOCH).days // 7


def select_prose_claim_window(
    claims: Sequence[ProseClaim],
    *,
    limit: int,
    now: datetime | None = None,
) -> tuple[list[ProseClaim], int]:
    """Return `(window_claims, outside_count)` rotating by `limit` each ISO week (#8648)."""
    total = len(claims)
    if total == 0 or limit <= 0:
        return [], total
    count = min(limit, total)
    start = (iso_week_index(now) * count) % total
    selected = [claims[(start + offset) % total] for offset in range(count)]
    return selected, max(0, total - count)


def collect_prose_claim_groups(
    repo: str,
    clone_dir: Path,
    claim_docs: Sequence[_ClaimDocument],
    *,
    settings: Settings | None = None,
    now: datetime | None = None,
    registry: Registry | None = None,
) -> list[FindingIssueGroup]:
    """Evaluate prose-only claims through `docs.prose_claim` and emit groups for `flag` (#8648)."""
    cfg = settings or load_settings()
    raw_mode = cfg.roadmap.decisions.get(POINT_NAME, Mode.OFF)
    mode = Mode(raw_mode)
    if mode is Mode.OFF:
        return []

    if registry is None:
        from devops_cli.roadmap.decision_registry import REGISTRY

        active_registry = REGISTRY
    else:
        active_registry = registry

    point = active_registry.point(POINT_NAME)
    chain = chain_of(point, cfg)
    if chain is None:
        return []

    claims = extract_prose_only_claims(claim_docs)
    if not claims:
        return []

    limit = cfg.roadmap.docs_audit.prose_claim_limit
    window, outside = select_prose_claim_window(claims, limit=limit, now=now)
    if outside > 0:
        logger.info(
            "docs.prose_claim evaluated %d claim(s); %d claim(s) outside window (limit=%d).",
            len(window),
            outside,
            limit,
        )

    groups: list[FindingIssueGroup] = []
    for claim in window:
        evidence = build_prose_claim_evidence(claim, clone_dir)
        subject = f"{claim.rel_path}:{claim.line}"
        record = chain.decide(evidence, subject=subject)
        if mode is not Mode.ON or record.band is not Band.FLAG:
            continue
        heading_note = f" ({claim.heading})" if claim.heading else ""
        groups.append(
            FindingIssueGroup(
                repo=repo,
                job="docs-audit",
                check=_PROSE_CLAIM_CHECK,
                key=subject,
                kind=claim.kind,
                category=claim.category,
                title=f"possible missing implementation in {subject}",
                findings=(
                    FindingEntry(
                        location=subject,
                        rule="possible-missing-implementation",
                        text=f"Possible missing implementation{heading_note}: {claim.text}",
                        proposed_fix=claim.proposed_fix,
                    ),
                ),
            )
        )
    return groups


__all__ = [
    "CUTS_FILE",
    "POINT_NAME",
    "PROSE_CLAIM_POINT",
    "QUESTION",
    "ProseClaim",
    "ProseClaimEvidence",
    "build_prose_claim_evidence",
    "collect_prose_claim_groups",
    "distinctive_terms",
    "extract_code_evidence",
    "extract_prose_only_claims",
    "iso_week_index",
    "select_prose_claim_window",
]
