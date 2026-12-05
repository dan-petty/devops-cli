"""Shared `devops-signal` HTML comment parser and formatter (#5175)."""

from __future__ import annotations

import json
import re
from typing import Final

from markdown_it import MarkdownIt
from pydantic import BaseModel, ConfigDict

from devops_cli.roadmap.steps.grade_check import parse_grade_marker

SIGNAL_KNOWN_FIELDS: Final[frozenset[str]] = frozenset(
    {"kind", "value", "job", "item", "version", "at", "source"}
)
SIGNAL_MAX_LINES: Final[int] = 20

_SIGNAL_OPENER: Final[str] = "<!-- devops-signal "
_SIGNAL_BLOCK_RE: Final[re.Pattern[str]] = re.compile(
    r"<!--\s*devops-signal\s+(?P<payload>.*?)\s*-->", re.DOTALL
)
_LINE_BREAK: Final[re.Pattern[str]] = re.compile(r"\r\n|\r|\n")
_BODY_MARKDOWN: Final[MarkdownIt] = MarkdownIt("commonmark").disable("inline")


class SignallinkError(ValueError):
    """Raised when a `devops-signal` comment block breaks schema or line bounds."""


class SignalLink(BaseModel):
    """Structured signal payload stored in a hidden Markdown comment (#5175)."""

    model_config = ConfigDict(frozen=True)

    kind: str
    value: float | int | bool
    job: str | None = None
    item: int | None = None
    version: str | None = None
    at: str | None = None
    source: str | None = None


def _block_spans(body: str) -> list[str]:
    starts = [0, *(found.end() for found in _LINE_BREAK.finditer(body))]
    blocks: list[str] = []
    for token in _BODY_MARKDOWN.parse(body):
        if token.type != "html_block" or token.map is None:
            continue
        first, after = token.map
        start = starts[first]
        end = starts[after] if after < len(starts) else len(body)
        blocks.append(body[start:end])
    return blocks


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
    if not isinstance(kind, str) or not kind:
        raise SignallinkError("devops-signal `kind` must be a non-empty string.")
    if "value" not in parsed:
        raise SignallinkError("devops-signal requires `value`.")
    value = parsed["value"]
    if isinstance(value, str) or not isinstance(value, (bool, int, float)):
        raise SignallinkError("devops-signal `value` must be a number or boolean.")
    return SignalLink(
        kind=kind,
        value=value,
        job=parsed.get("job"),
        item=parsed.get("item"),
        version=parsed.get("version"),
        at=parsed.get("at"),
        source=parsed.get("source"),
    )


def format_signal_link(link: SignalLink) -> str:
    """Format `link` as one `<!-- devops-signal {...} -->` hidden HTML comment."""
    payload: dict[str, object] = {"kind": link.kind, "value": link.value}
    for key in ("job", "item", "version", "at", "source"):
        val = getattr(link, key)
        if val is not None:
            payload[key] = val
    return f"{_SIGNAL_OPENER}{json.dumps(payload, separators=(',', ':'))} -->"


def parse_signal_links(body: str) -> tuple[SignalLink, ...]:
    """Extract all valid `devops-signal` and `devops-job-grade` links from CommonMark blocks."""
    links: list[SignalLink] = []
    for block in _block_spans(body):
        for match in _SIGNAL_BLOCK_RE.finditer(block):
            comment_text = match.group(0)
            if len(comment_text.splitlines()) > SIGNAL_MAX_LINES:
                raise SignallinkError(f"devops-signal block exceeds {SIGNAL_MAX_LINES} lines.")
            links.append(_validate_signal_payload(match.group("payload")))
        if grade_marker := parse_grade_marker(block):
            grade_val: int | bool = int(grade_marker.grade) if grade_marker.grade.isdigit() else 0
            links.append(
                SignalLink(
                    kind="job_grade",
                    value=grade_val,
                    job=grade_marker.job,
                    source="grade_check",
                )
            )
    return tuple(links)


__all__ = [
    "SIGNAL_KNOWN_FIELDS",
    "SIGNAL_MAX_LINES",
    "SignalLink",
    "SignallinkError",
    "format_signal_link",
    "parse_signal_links",
]
