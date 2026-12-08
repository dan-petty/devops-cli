"""Shared `devops-signal` HTML comment parser and formatter (#5175)."""

from __future__ import annotations

import json
import re
from datetime import date as calendar_date
from typing import Any, Final

from markdown_it import MarkdownIt
from pydantic import BaseModel, ConfigDict, Field

from devops_cli.roadmap.steps.grade_check import parse_grade_marker

SIGNAL_KNOWN_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "kind",
        "value",
        "job",
        "item",
        "version",
        "at",
        "source",
        "class",
        "measure",
        "path",
        "name",
        "error_kind",
        "row",
        "tool",
        "error_class",
        "setting",
        "fact",
        "expect",
        "role",
        "repo",
    }
)
SIGNAL_ROLES: Final[frozenset[str]] = frozenset({"fix", "guard", "measure"})
SIGNAL_EXPECTS: Final[frozenset[str]] = frozenset({"up", "down", "equal"})
_SIGNAL_STRING_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "job",
        "version",
        "at",
        "source",
        "class",
        "measure",
        "path",
        "name",
        "error_kind",
        "row",
        "tool",
        "error_class",
        "setting",
        "fact",
        "expect",
        "role",
        "repo",
    }
)
SIGNAL_MAX_LINES: Final[int] = 20
STUDY_LINE_VERSION: Final[int] = 1
STUDY_KNOWN_FIELDS: Final[frozenset[str]] = frozenset({"v", "date", "topic", "decision"})

_SIGNAL_OPENER: Final[str] = "<!-- devops-signal "
_SIGNAL_BLOCK_RE: Final[re.Pattern[str]] = re.compile(
    r"<!--\s*devops-signal\s+(?P<payload>.*?)\s*-->", re.DOTALL
)
_STUDY_OPENER: Final[str] = "<!-- devops-study: "
_STUDY_BLOCK_RE: Final[re.Pattern[str]] = re.compile(
    r"<!--\s*devops-study:\s*(?P<payload>.*?)\s*-->", re.DOTALL
)
_STUDY_DATE_RE: Final[re.Pattern[str]] = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_LINE_BREAK: Final[re.Pattern[str]] = re.compile(r"\r\n|\r|\n")
_BODY_MARKDOWN: Final[MarkdownIt] = MarkdownIt("commonmark").disable("inline")


class SignallinkError(ValueError):
    """Raised when a `devops-signal` comment block breaks schema or line bounds."""


class StudyLineError(SignallinkError):
    """Raised when a `devops-study` comment block breaks schema, types, date, or line bounds."""


class SignalLink(BaseModel):
    """Structured signal payload stored in a hidden Markdown comment (#5175, #5219)."""

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    kind: str
    value: float | int | bool | None = None
    job: str | None = None
    item: int | None = None
    version: str | None = None
    at: str | None = None
    source: str | None = None
    signal_class: str | None = Field(default=None, alias="class")
    measure: str | None = None
    path: str | None = None
    name: str | None = None
    error_kind: str | None = None
    row: str | None = None
    tool: str | None = None
    error_class: str | None = None
    setting: str | None = None
    fact: str | None = None
    expect: str | None = None
    role: str | None = None
    repo: str | None = None


class InvalidSignalLine(BaseModel):
    """A refused `devops-signal` block kept with its line text and reason (#5219)."""

    model_config = ConfigDict(frozen=True)

    line: int
    raw: str
    error: str


class SignalLinkParseResult(BaseModel):
    """Valid signal links and refused blocks parsed from one Markdown body (#5219)."""

    model_config = ConfigDict(frozen=True)

    links: tuple[SignalLink, ...] = ()
    invalid: tuple[InvalidSignalLine, ...] = ()


class StudyLine(BaseModel):
    """Design-study record stored in a hidden issue comment (#5222)."""

    model_config = ConfigDict(frozen=True)

    v: int = STUDY_LINE_VERSION
    date: str
    topic: str
    decision: str


def _block_spans(body: str) -> list[tuple[int, str]]:
    starts = [0, *(found.end() for found in _LINE_BREAK.finditer(body))]
    blocks: list[tuple[int, str]] = []
    for token in _BODY_MARKDOWN.parse(body):
        if token.type != "html_block" or token.map is None:
            continue
        first, after = token.map
        start = starts[first]
        end = starts[after] if after < len(starts) else len(body)
        blocks.append((first + 1, body[start:end]))
    return blocks


def _validate_signal_fields(parsed: dict[str, Any]) -> None:
    if "value" in parsed:
        value = parsed["value"]
        if isinstance(value, str) or not isinstance(value, (bool, int, float)):
            raise SignallinkError("devops-signal `value` must be a number or boolean.")
    if "item" in parsed and parsed["item"] is not None:
        item_val = parsed["item"]
        if isinstance(item_val, bool) or not isinstance(item_val, int):
            raise SignallinkError("devops-signal `item` must be an integer.")
    for key in _SIGNAL_STRING_FIELDS:
        if key in parsed and parsed[key] is not None:
            field_val = parsed[key]
            if not isinstance(field_val, str) or not field_val.strip():
                raise SignallinkError(f"devops-signal `{key}` must be a non-empty string.")
    if (role := parsed.get("role")) is not None and role not in SIGNAL_ROLES:
        raise SignallinkError(
            f"devops-signal `role` must be one of {', '.join(sorted(SIGNAL_ROLES))}."
        )
    if (expect := parsed.get("expect")) is not None and expect not in SIGNAL_EXPECTS:
        raise SignallinkError(
            f"devops-signal `expect` must be one of {', '.join(sorted(SIGNAL_EXPECTS))}."
        )


def _validate_signal_payload(raw: str) -> SignalLink:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SignallinkError(f"Malformed devops-signal JSON payload: {exc}") from exc
    if not isinstance(parsed, dict):
        raise SignallinkError("devops-signal payload must be a JSON object.")
    unknown = sorted(set(parsed) - SIGNAL_KNOWN_FIELDS)
    if unknown:
        raise SignallinkError(f"Unknown devops-signal fields: {', '.join(unknown)}")
    kind = parsed.get("kind")
    if not isinstance(kind, str) or not kind.strip():
        raise SignallinkError("devops-signal `kind` must be a non-empty string.")
    _validate_signal_fields(parsed)
    return SignalLink.model_validate(dict(parsed))


def _require_non_empty_str(parsed: dict[str, object], key: str, *, line: int) -> str:
    value = parsed.get(key)
    if not isinstance(value, str) or not value.strip():
        raise StudyLineError(f"Line {line}: devops-study field `{key}` must be a non-empty string.")
    return value


def _validate_study_payload(raw: str, *, line: int) -> StudyLine:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise StudyLineError(f"Line {line}: malformed devops-study JSON payload: {exc}") from exc
    if not isinstance(parsed, dict):
        raise StudyLineError(f"Line {line}: devops-study payload must be a JSON object.")
    unknown = sorted(set(parsed) - STUDY_KNOWN_FIELDS)
    if unknown:
        raise StudyLineError(f"Line {line}: unknown devops-study fields: {', '.join(unknown)}")
    missing = sorted(STUDY_KNOWN_FIELDS - set(parsed))
    if missing:
        raise StudyLineError(f"Line {line}: missing devops-study fields: {', '.join(missing)}")
    version = parsed.get("v")
    if isinstance(version, bool) or not isinstance(version, int) or version != STUDY_LINE_VERSION:
        raise StudyLineError(
            f"Line {line}: devops-study field `v` must be integer {STUDY_LINE_VERSION}."
        )
    raw_date = _require_non_empty_str(parsed, "date", line=line)
    if _STUDY_DATE_RE.fullmatch(raw_date) is None:
        raise StudyLineError(f"Line {line}: devops-study field `date` must match YYYY-MM-DD.")
    try:
        calendar_date.fromisoformat(raw_date)
    except ValueError as exc:
        raise StudyLineError(
            f"Line {line}: invalid devops-study calendar date `{raw_date}`."
        ) from exc
    return StudyLine(
        v=version,
        date=raw_date,
        topic=_require_non_empty_str(parsed, "topic", line=line),
        decision=_require_non_empty_str(parsed, "decision", line=line),
    )


def format_signal_link(link: SignalLink) -> str:
    """Format `link` as one `<!-- devops-signal {...} -->` hidden HTML comment."""
    payload = link.model_dump(by_alias=True, exclude_none=True)
    return f"{_SIGNAL_OPENER}{json.dumps(payload, separators=(',', ':'))} -->"


def format_study_link(study: StudyLine) -> str:
    """Format `study` as one `<!-- devops-study: {...} -->` hidden HTML comment."""
    payload: dict[str, object] = {
        "v": study.v,
        "date": study.date,
        "topic": study.topic,
        "decision": study.decision,
    }
    return f"{_STUDY_OPENER}{json.dumps(payload, separators=(',', ':'))} -->"


def scan_signal_links(body: str) -> SignalLinkParseResult:
    """Extract valid `devops-signal` / `devops-job-grade` links and record invalid signal lines."""
    links: list[SignalLink] = []
    invalid: list[InvalidSignalLine] = []
    for block_start, block in _block_spans(body):
        for match in _SIGNAL_BLOCK_RE.finditer(block):
            line = block_start + block[: match.start()].count("\n")
            comment_text = match.group(0)
            if len(comment_text.splitlines()) > SIGNAL_MAX_LINES:
                invalid.append(
                    InvalidSignalLine(
                        line=line,
                        raw=comment_text,
                        error=f"devops-signal block exceeds {SIGNAL_MAX_LINES} lines.",
                    )
                )
                continue
            try:
                links.append(_validate_signal_payload(match.group("payload")))
            except SignallinkError as exc:
                invalid.append(InvalidSignalLine(line=line, raw=comment_text, error=str(exc)))
        if grade_marker := parse_grade_marker(block):
            grade_val: int | bool = int(grade_marker.grade) if grade_marker.grade.isdigit() else 0
            links.append(
                SignalLink(
                    kind="job_grade",
                    value=grade_val,
                    job=grade_marker.job,
                    repo=grade_marker.repo,
                    source="grade_check",
                )
            )
    return SignalLinkParseResult(links=tuple(links), invalid=tuple(invalid))


def parse_signal_links(body: str) -> tuple[SignalLink, ...]:
    """Extract all valid `devops-signal` and `devops-job-grade` links from CommonMark blocks."""
    scanned = scan_signal_links(body)
    if scanned.invalid:
        raise SignallinkError(scanned.invalid[0].error)
    return scanned.links


def parse_study_links(body: str) -> tuple[StudyLine, ...]:
    """Extract all valid `devops-study` records from CommonMark HTML blocks."""
    studies: list[StudyLine] = []
    for block_start, block in _block_spans(body):
        for match in _STUDY_BLOCK_RE.finditer(block):
            line = block_start + block[: match.start()].count("\n")
            comment_text = match.group(0)
            if len(comment_text.splitlines()) > SIGNAL_MAX_LINES:
                raise StudyLineError(
                    f"Line {line}: devops-study block exceeds {SIGNAL_MAX_LINES} lines."
                )
            studies.append(_validate_study_payload(match.group("payload"), line=line))
    return tuple(studies)


__all__ = [
    "SIGNAL_EXPECTS",
    "SIGNAL_KNOWN_FIELDS",
    "SIGNAL_MAX_LINES",
    "SIGNAL_ROLES",
    "STUDY_KNOWN_FIELDS",
    "STUDY_LINE_VERSION",
    "InvalidSignalLine",
    "SignalLink",
    "SignalLinkParseResult",
    "SignallinkError",
    "StudyLine",
    "StudyLineError",
    "format_signal_link",
    "format_study_link",
    "parse_signal_links",
    "parse_study_links",
    "scan_signal_links",
]
