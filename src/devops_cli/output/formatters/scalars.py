"""Scalar, primitive, badge, link, duration, and serialization output formatters."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from devops_cli.config.defaults import (
    DEFAULT_BADGE_FAIL_COLOR,
    DEFAULT_BADGE_OK_COLOR,
    DEFAULT_BADGE_WARN_COLOR,
    DEFAULT_CODE_SPAN_COLOR,
    DEFAULT_FORMAT_TYPE,
    DEFAULT_JSON_INDENT,
)
from devops_cli.core.timestamps import parse_iso_utc
from devops_cli.lang import MESSAGES
from devops_cli.output.markup import escape_text
from devops_cli.output.models import StatusRole

SEV_COLOR_MAP: dict[str, str] = {
    "CRITICAL": "sev.critical",
    "HIGH": "sev.high",
    "MEDIUM": "sev.medium",
    "LOW": "sev.low",
    "INFO": "sev.info",
    "INFORMATIONAL": "sev.info",
}

_STATUS_SPEC: dict[StatusRole, tuple[str, str, str]] = {
    StatusRole.OK: ("✓", "OK", "status.ok"),
    StatusRole.WARN: ("!", "Warn", "status.warn"),
    StatusRole.ERROR: ("✗", "Fail", "status.error"),
    StatusRole.INFO: ("i", "Info", "status.info"),
    StatusRole.UNKNOWN: ("?", "Not known", "status.info"),
}

_STATUS_ALIASES: dict[str, StatusRole] = {
    "ok": StatusRole.OK,
    "success": StatusRole.OK,
    "warn": StatusRole.WARN,
    "warning": StatusRole.WARN,
    "error": StatusRole.ERROR,
    "fail": StatusRole.ERROR,
    "info": StatusRole.INFO,
}


def format_status(role: StatusRole | str, *, styled: bool = True) -> str:
    """Format a status role with its canonical mark and word, such as `✓ OK`. A word of no role has no
    known state (`? Not known`)."""
    resolved = (
        role
        if isinstance(role, StatusRole)
        else _STATUS_ALIASES.get(role.strip().lower(), StatusRole.UNKNOWN)
    )
    mark, word, style = _STATUS_SPEC[resolved]
    label = f"{mark} {word}"
    return f"[{style}]{label}[/{style}]" if styled else label


RECOMMENDATION_COLOR_MAP: dict[str, str] = {
    "APPROVE": "green",
    "REQUEST CHANGES": "yellow",
    "BLOCK": "red",
}


def format_location(
    file_path: str | Path,
    start_line: int | None = None,
    end_line: int | None = None,
) -> str:
    """Format a source code or artifact location in canonical `filename.ext:n-n` syntax."""
    path_str = str(file_path)
    if start_line is not None and end_line is not None and start_line != end_line:
        return f"{path_str}:{start_line}-{end_line}"
    if start_line is not None:
        return f"{path_str}:{start_line}"
    return path_str


def _prepare_serializable_data(data: Any) -> Any:
    """Normalize Pydantic models or collections of models for serialization."""
    if hasattr(data, "model_dump"):
        return data.model_dump()
    if isinstance(data, list):
        return [item.model_dump() if hasattr(item, "model_dump") else item for item in data]
    return data


def format_serialized(
    data: Any,
    format_type: str = DEFAULT_FORMAT_TYPE,
    *,
    indent: int = DEFAULT_JSON_INDENT,
) -> str:
    """Serialize any data structure or Pydantic model into formatted JSON or YAML."""
    prepared = _prepare_serializable_data(data)
    fmt = format_type.lower()
    if fmt in ("yaml", "yml"):
        import yaml

        # `yaml.dump` writes a Python-specific tag for anything it does not recognise, so
        # an enum came out as `!!python/object/apply:...` -- not portable YAML, and
        # `yaml.safe_load` refuses to read it back. Passing the values through JSON first
        # coerces enums, paths and datetimes exactly as the JSON branch does, so the two
        # formats describe the same data rather than merely claiming to.
        plain = json.loads(json.dumps(prepared, default=str))
        return yaml.safe_dump(plain, sort_keys=False, default_flow_style=False)
    return json.dumps(prepared, indent=indent, default=str)


def format_json(data: Any, *, indent: int = DEFAULT_JSON_INDENT) -> str:
    """Serialize any data structure or Pydantic model into formatted JSON."""
    return format_serialized(data, format_type=DEFAULT_FORMAT_TYPE, indent=indent)


def format_yaml(data: Any) -> str:
    """Serialize any data structure or Pydantic model into formatted YAML."""
    return format_serialized(data, format_type="yaml")


def format_status_badge(
    status: str | bool,
    *,
    label: str | None = None,
    ok_color: str = DEFAULT_BADGE_OK_COLOR,
    fail_color: str = DEFAULT_BADGE_FAIL_COLOR,
    warn_color: str = DEFAULT_BADGE_WARN_COLOR,
) -> str:
    """Format a styled Rich status badge string."""
    if isinstance(status, bool):
        color = ok_color if status else fail_color
        text = (
            label
            if label is not None
            else (MESSAGES.badges.active if status else MESSAGES.badges.disabled)
        )
        return f"[{color}]{escape_text(str(text))}[/{color}]"

    norm = str(status).strip().lower()
    if norm in (
        "ok",
        "true",
        "active",
        "healthy",
        "pass",
        "passed",
        "connected",
        "clean",
        "approve",
    ):
        color = ok_color
    elif norm in ("warn", "warning", "mitigated", "request changes"):
        color = warn_color
    else:
        color = fail_color

    text = label if label is not None else str(status)
    return f"[{color}]{escape_text(str(text))}[/{color}]"


def format_link(url: str, text: str | None = None) -> str:
    """Format a clickable terminal hyperlink in Rich markup syntax."""
    display = text or url
    return f"[link={escape_text(url)}]{escape_text(display)}[/link]"


def _format_seconds(seconds: float, precision: int) -> str:
    """Format duration under 60 seconds with requested decimal precision."""
    if precision == 0:
        return f"{int(seconds)}s"
    if precision == 1:
        return f"{seconds:.1f}s"
    return f"{seconds:.2f}s"


def _format_minutes(seconds: float, precision: int) -> str:
    """Format duration under 1 hour with minute and remainder second carrying."""
    minutes, rem_sec = divmod(seconds, 60.0)
    rem_sec = round(rem_sec, precision)
    if rem_sec >= 60.0:
        minutes += 1
        rem_sec = 0.0
    if minutes >= 60:
        return f"{int(minutes // 60)}h"

    if rem_sec < 1e-4:
        return f"{int(minutes)}m"
    if precision == 0:
        return f"{int(minutes)}m {int(rem_sec)}s"
    if precision == 1:
        return f"{int(minutes)}m {rem_sec:.1f}s"
    if abs(rem_sec - round(rem_sec)) < 1e-4:
        return f"{int(minutes)}m {int(rem_sec)}s"
    return f"{int(minutes)}m {rem_sec:.2f}s"


def _format_hours(seconds: float) -> str:
    """Format duration between 1 hour and 24 hours with minute and second carrying."""
    hours, remainder = divmod(seconds, 3600.0)
    minutes, rem_sec = divmod(remainder, 60.0)
    rem_sec = float(round(rem_sec))
    if rem_sec >= 60.0:
        minutes += 1
        rem_sec = 0.0
    if minutes >= 60:
        hours += 1
        minutes = 0
    if hours >= 24:
        return f"{int(hours // 24)}d"
    parts = [f"{int(hours)}h"]
    if minutes > 0 or rem_sec >= 1.0:
        parts.append(f"{int(minutes)}m")
    if rem_sec >= 1.0:
        parts.append(f"{int(rem_sec)}s")
    return " ".join(parts)


def _format_days(seconds: float) -> str:
    """Format duration of 24 hours or greater."""
    days, remainder = divmod(seconds, 86400.0)
    hours, remainder = divmod(remainder, 3600.0)
    minutes, _ = divmod(remainder, 60.0)
    parts = [f"{int(days)}d"]
    if hours > 0 or minutes > 0:
        parts.append(f"{int(hours)}h")
    if minutes > 0:
        parts.append(f"{int(minutes)}m")
    return " ".join(parts)


def format_duration(seconds: float, *, precision: int | None = None) -> str:
    """Format a time duration into a concise, human-readable string.

    Rounds to whole seconds on all time outputs unless the total time is less than 10 seconds.
    """
    if seconds <= 0.0:
        return "0.00s"
    if seconds < 0.001:
        return f"{seconds * 1_000_000:.0f}\u00b5s"
    if seconds < 1.0:
        return f"{seconds * 1000:.1f}ms"

    effective_precision = (2 if seconds < 10.0 else 0) if precision is None else precision
    rounded_total = round(seconds, effective_precision)
    if rounded_total < 60.0:
        return _format_seconds(rounded_total, effective_precision)
    if rounded_total < 3600.0:
        return _format_minutes(rounded_total, effective_precision)
    if rounded_total < 86400.0:
        return _format_hours(rounded_total)
    return _format_days(rounded_total)


def format_latency(ms: float) -> str:
    """Format a network or span latency in milliseconds."""
    return f"{ms:.1f}ms"


def format_bytes(raw: int | float | None) -> str:
    """Format raw byte counts into a concise human-readable unit string (B, KB, MB, GB, TB)."""
    n: float = float(raw or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024.0:
            return f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} TB"


def format_timestamp_age(created_at: str) -> str:
    """Convert an ISO-8601 creation timestamp to a concise human-readable age string."""
    import datetime

    try:
        created = parse_iso_utc(created_at)
        now = datetime.datetime.now(datetime.UTC)
        delta = now - created
        hours, remainder = divmod(int(delta.total_seconds()), 3600)
        minutes, seconds = divmod(remainder, 60)
        if delta.days > 0:
            return f"{delta.days}d{hours}h"
        if hours > 0:
            return f"{hours}h{minutes}m"
        if minutes > 0:
            return f"{minutes}m{seconds}s"
        return f"{seconds}s"
    except ValueError, TypeError, AttributeError:
        return "—"


def format_severity(severity: str) -> str:
    """Format an issue or dependency vulnerability severity tag with standard theme roles."""
    sev_upper = severity.strip().upper()
    if sev_upper == "CLEAN":
        return "[status.ok]CLEAN[/status.ok]"
    role = SEV_COLOR_MAP.get(sev_upper, "sev.info")
    return f"[{role}]{sev_upper}[/{role}]"


_FINDING_STATUS_MARKUP_MAP: dict[str, str] = {
    "VERIFIED": f"[status.ok]{MESSAGES.badges.verified}[/status.ok]",
    "MITIGATED": f"[accent]{MESSAGES.badges.mitigated}[/accent]",
    "FLAGGED": f"[status.warn]{MESSAGES.badges.flagged}[/status.warn]",
    "INVALIDATED": f"[status.error]{MESSAGES.badges.invalidated}[/status.error]",
}


def format_finding_status_badge(
    status: str, verified: bool = False, mitigated: bool = False
) -> str:
    """Format finding verification status badge with consistent color styles."""
    norm = status.strip().upper()
    if mitigated:
        return _FINDING_STATUS_MARKUP_MAP["MITIGATED"]
    if verified and norm != "MITIGATED":
        return _FINDING_STATUS_MARKUP_MAP["VERIFIED"]
    return _FINDING_STATUS_MARKUP_MAP.get(norm, f"[muted]{MESSAGES.badges.unverified}[/muted]")


def format_review_recommendation(recommendation: str) -> str:
    """Format persona review recommendation verdict badge."""
    rec_upper = recommendation.strip().upper()
    color = RECOMMENDATION_COLOR_MAP.get(rec_upper, "muted")
    return f"[bold][{color}]{rec_upper}[/{color}][/bold]"


def format_code_span(text: str, color: str = DEFAULT_CODE_SPAN_COLOR) -> str:
    """Format a snippet of code or identifier in Rich styled markup."""
    return f"[{color}]{text}[/{color}]"


def format_key_value_pairs(
    items: dict[str, Any] | Sequence[tuple[str, Any]],
) -> list[list[str]]:
    """Convert a dictionary or sequence of key-value pairs into formatted table rows."""
    pairs = items.items() if isinstance(items, dict) else items
    return [[str(k), str(v)] for k, v in pairs]


def _format_symbol_lines(sym: Any) -> list[str]:
    lines: list[str] = []
    kind = getattr(sym, "kind", "")
    name = getattr(sym, "name", "")
    docstring = getattr(sym, "docstring", None)
    signature = getattr(sym, "signature", "")
    if kind == "class":
        lines.append(f"  class {name}:")
        if docstring:
            lines.append(f"    # {docstring}")
        for m in getattr(sym, "children", []):
            m_name = getattr(m, "name", "")
            m_sig = getattr(m, "signature", "")
            lines.append(f"    def {m_name}{m_sig}")
    elif kind == "function":
        lines.append(f"  def {name}{signature}")
        if docstring:
            lines.append(f"    # {docstring}")
    return lines


def format_repo_map_text(file_nodes: list[Any]) -> str:
    """Render repository symbol map as clean, indented ASCII text."""
    lines: list[str] = []
    for f in file_nodes:
        path_str = getattr(f, "path", str(f))
        line_count = getattr(f, "line_count", 0)
        lines.append(f"{path_str} ({line_count} lines):")
        for sym in getattr(f, "symbols", []):
            lines.extend(_format_symbol_lines(sym))
        lines.append("")
    return "\n".join(lines).strip()
