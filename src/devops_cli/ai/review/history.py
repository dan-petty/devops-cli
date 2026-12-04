"""Review history: the completed sessions in a reviews directory, one counted per subject (#607).

Every session records its subject: the target type and ref it reviewed, and a digest of the
review pages. A re-review, or each run of `devops review benchmark`, is a repeat of one subject,
and the figures that compare sessions count one session per subject. That session is the one
with the most human verdicts, then the most findings with a person's or the machine's verdict,
then the newest. A machine re-run, or a run whose verification was skipped, never displaces
verdicts a person wrote, including those on candidates that stay out of findings.json. An
agent's verdict (`verified_by="agent"`, #949) counts in neither tier, so it never raises its
session above another.

The session being compared is left out before repeats collapse, so it is never part of its own
history, and earlier sessions of its subject still count once. Sessions written before subjects
existed each count on their own: target-only when they have a profile.json, unkeyed otherwise. A
key never comes from a directory name.

The reader parses only the fields the figures read. A full `ReviewSessionPayload` parse normalizes
every finding's verification criteria, which took seconds over one workstation's history.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import AliasChoices, BaseModel, Field, field_validator, model_validator

from devops_cli.ai.review.profile import ReviewProfile
from devops_cli.ai.review_schema import (
    CitedCode,
    assign_category,
    normalize_finding_status,
    parse_finding_references,
)
from devops_cli.ai.run_store import digest
from devops_cli.config.constants import (
    CONST_REVIEW_CANDIDATES_FILENAME,
    CONST_REVIEW_FINDINGS_FILENAME,
    CONST_STATUS_UNVERIFIED,
    CONST_VERIFIED_BY_AGENT,
    CONST_VERIFIED_BY_HUMAN,
)
from devops_cli.config.defaults import DEFAULT_FINDING_STATUS

logger = logging.getLogger(__name__)

# Ranks a session whose findings.json has no readable time below every dated one.
_UNDATED = datetime.min.replace(tzinfo=UTC)


def review_subject(target_type: str, target_ref: str, pages: Sequence[str]) -> dict[str, str]:
    """What a review session reviewed: its target, and a digest of the payloads it analyzed.

    The pages are the diff or file contents after paging and redaction, so one rule covers PRs,
    branches, working-tree diffs and paths, with no git or GitHub call.
    """
    pages_digest = hashlib.sha256("\n".join(pages).encode()).hexdigest()[:16]
    return {"type": target_type, "ref": target_ref, "input": pages_digest}


def subject_key(subject: dict[str, str]) -> str | None:
    """Equal for sessions of one subject; None for a session that records no subject.

    `digest({})` is a single value, which would collapse every older session into one.
    """
    return digest(subject) if subject else None


class HistoryFinding(BaseModel):
    """The fields of a saved finding that history's figures read.

    Its category is assigned as a `Finding`'s is, so a finding saved before the taxonomy
    existed (#948) counts under the class a full parse would give it.
    """

    title: str = ""
    location: str = ""
    severity: str = ""
    # The file and line the location cites, repository-relative, as the review read them (#950).
    cited_code: CitedCode | None = None
    category: str | None = None
    category_raw: str | None = None
    references: list[str] = Field(default_factory=list)
    status: str = DEFAULT_FINDING_STATUS
    verified_by: str | None = None
    producer: str = Field(default="", validation_alias=AliasChoices("producer", "persona"))

    @property
    def persona(self) -> str:
        return self.producer

    @field_validator("status", mode="before")
    @classmethod
    def _normalize_status(cls, v: object) -> str:
        return normalize_finding_status(v)

    @field_validator("references", mode="before")
    @classmethod
    def _clean_references(cls, v: object) -> list[str]:
        return parse_finding_references(v)

    @model_validator(mode="after")
    def _assign_category(self) -> HistoryFinding:
        self.category, raw = assign_category(self.category, self.references, self.title)
        self.category_raw = self.category_raw or raw
        return self


class HistoryPayload(BaseModel):
    """The fields of findings.json and candidates.json that history and the review scorer read."""

    generated_at: str = ""
    subject: dict[str, str] = Field(default_factory=dict)
    findings: list[HistoryFinding] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ReviewSessionRecord:
    """One completed review session, as history reads it."""

    path: Path
    subject_key: str | None
    # The profile.json target of a session that has one.
    target: str | None
    generated_at: datetime | None
    # findings.json: the reported findings with the verdicts `devops review verify` gave them,
    # and the candidates a VERIFIED or MITIGATED verdict moved there (#949).
    findings: tuple[HistoryFinding, ...]
    # Every finding the session raised: candidates.json, or findings.json without one.
    raised: tuple[HistoryFinding, ...]

    @property
    def rank(self) -> tuple[int, int, datetime, str]:
        """Orders the sessions of one subject; the highest is the one history counts.

        A person's verdict on a finding in findings.json is recorded on the candidate it reports
        too, and a verdict on a candidate kept out of findings.json is only in candidates.json,
        so the larger of the two files' counts is the session's count of a person's verdicts.
        """
        human = max(_human_verdicts(self.findings), _human_verdicts(self.raised))
        judged = sum(
            1
            for f in self.raised
            if f.status != CONST_STATUS_UNVERIFIED and f.verified_by != CONST_VERIFIED_BY_AGENT
        )
        return human, judged, self.generated_at or _UNDATED, self.path.name


def _human_verdicts(findings: Sequence[HistoryFinding]) -> int:
    return sum(1 for f in findings if f.verified_by == CONST_VERIFIED_BY_HUMAN)


@dataclass(frozen=True, slots=True)
class ReviewHistory:
    """The completed sessions in a reviews directory, and the ones its figures count."""

    sessions: tuple[ReviewSessionRecord, ...]
    counted: tuple[ReviewSessionRecord, ...]

    @property
    def repeats(self) -> int:
        """Sessions left out because another session of their subject counts."""
        return len(self.sessions) - len(self.counted)

    @property
    def target_only(self) -> int:
        """Sessions without a subject that have a profile target."""
        return sum(1 for s in self.sessions if s.subject_key is None and s.target is not None)

    @property
    def unkeyed(self) -> int:
        """Sessions with neither a subject nor a profile target."""
        return sum(1 for s in self.sessions if s.subject_key is None and s.target is None)


def load_review_history(reviews_dir: Path) -> ReviewHistory:
    """Read the completed sessions under `reviews_dir` and pick the ones the figures count."""
    if not reviews_dir.is_dir():
        return ReviewHistory(sessions=(), counted=())
    sessions = tuple(
        _read_session(session_dir)
        for session_dir in sorted(reviews_dir.iterdir())
        if (session_dir / CONST_REVIEW_FINDINGS_FILENAME).is_file()
    )
    return ReviewHistory(sessions=sessions, counted=_count_once_per_subject(sessions))


def _count_once_per_subject(
    sessions: tuple[ReviewSessionRecord, ...],
) -> tuple[ReviewSessionRecord, ...]:
    """Keep the highest-ranked session of each subject, and every session without one."""
    best: dict[str, ReviewSessionRecord] = {}
    for session in sessions:
        if session.subject_key is None:
            continue
        current = best.get(session.subject_key)
        if current is None or session.rank > current.rank:
            best[session.subject_key] = session
    return tuple(s for s in sessions if s.subject_key is None or best[s.subject_key] is s)


def _read_session(session_dir: Path) -> ReviewSessionRecord:
    """Read a session; an unreadable findings.json leaves it with no findings and no subject."""
    reported = _read_payload(session_dir / CONST_REVIEW_FINDINGS_FILENAME) or HistoryPayload()
    candidates = _read_payload(session_dir / CONST_REVIEW_CANDIDATES_FILENAME)
    profile = ReviewProfile.load(session_dir)
    return ReviewSessionRecord(
        path=session_dir,
        subject_key=subject_key(reported.subject),
        target=profile.target if profile is not None else None,
        generated_at=_parse_generated_at(reported.generated_at),
        findings=tuple(reported.findings),
        raised=tuple((candidates if candidates is not None else reported).findings),
    )


def _read_payload(path: Path) -> HistoryPayload | None:
    """The history fields of a session file; None when it is missing or cannot be read."""
    if not path.is_file():
        return None
    try:
        return HistoryPayload.model_validate_json(path.read_bytes())
    except (OSError, ValueError) as exc:
        logger.debug("Skipping unreadable review session file %s: %s", path, exc)
        return None


def _parse_generated_at(stamp: str) -> datetime | None:
    """When a session was written; a stamp without an offset is local time."""
    try:
        parsed = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    # Older review sessions stamped local time without an offset before #607.
    return parsed if parsed.tzinfo is not None else parsed.astimezone()


def tally_findings(
    findings: Sequence[HistoryFinding],
) -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
    """Count findings by status, and by producer in total and invalidated."""
    by_status: dict[str, int] = {"VERIFIED": 0, "UNVERIFIED": 0, "INVALIDATED": 0, "MITIGATED": 0}
    by_producer_total: dict[str, int] = {}
    by_producer_invalidated: dict[str, int] = {}
    for f in findings:
        by_status[f.status] = by_status.get(f.status, 0) + 1
        raw = (getattr(f, "producer", "") or getattr(f, "persona", "") or "").strip()
        producers = [p.strip() for p in raw.split(",") if p.strip()] or ["unknown"]
        for producer in producers:
            by_producer_total[producer] = by_producer_total.get(producer, 0) + 1
            if f.status == "INVALIDATED":
                by_producer_invalidated[producer] = by_producer_invalidated.get(producer, 0) + 1
    return by_status, by_producer_total, by_producer_invalidated
