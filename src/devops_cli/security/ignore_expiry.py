"""Read-only detector for expiring scanner ignore entries (#8318)."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final

import yaml

_WARNING_DAYS: Final[int] = 3
_URGENT_DAYS: Final[int] = 1
_ISSUE_PATTERN: Final[re.Pattern[str]] = re.compile(r"#\d+")
_YAML_SECTIONS: Final[tuple[str, ...]] = ("misconfigurations", "vulnerabilities")
# The ignore file of each scanner, beside its reader (#8749, #8989). `trivy config` reads
# `.trivyignore.yaml` with `--ignorefile`; `trivy fs` reads the plain-text `.trivyignore` only.
# A `<name>-ignore.yaml` file belongs to the scanner `<name>` and needs no row.
_IGNORE_FILE_SCANNERS: Final[tuple[tuple[str, str], ...]] = (
    (".trivyignore.yaml", "trivy-config"),
    ("osv-scanner.toml", "osv-scanner"),
)
_CUSTOM_IGNORE_SUFFIX: Final[str] = "-ignore.yaml"
_UV_AUDIT_EXPIRES_RE: Final[re.Pattern[str]] = re.compile(
    r"\bexpires:?\s+(\d{4}-\d{2}-\d{2})\b", re.IGNORECASE
)
_UV_AUDIT_ENTRY_RE: Final[re.Pattern[str]] = re.compile(r'^\s*"([^"]+)"\s*,?\s*(#.*)?$')
_UV_AUDIT_LIST_START_RE: Final[re.Pattern[str]] = re.compile(
    r"^\s*(?:ignore|ignore-until-fixed)\s*=\s*\["
)


@dataclass(frozen=True)
class IgnoreExpiryEntry:
    """One ignore entry whose expiry falls within the warning window or has passed."""

    finding_id: str
    expires_on: date
    issue: str
    source: str
    days_left: int

    @property
    def is_urgent(self) -> bool:
        """Whether the entry ends within one UTC day or has already ended."""
        return self.days_left <= _URGENT_DAYS

    def format_line(self) -> str:
        """Format one summary line holding finding ID, end date, and tracking issue."""
        return f"{self.finding_id}  {self.expires_on.isoformat()}  {self.issue}"

    def as_dict(self) -> dict[str, Any]:
        """Serialize entry fields for JSON scan report output."""
        return {
            "finding_id": self.finding_id,
            "expires_on": self.expires_on.isoformat(),
            "issue": self.issue,
            "source": self.source,
            "days_left": self.days_left,
            "urgent": self.is_urgent,
        }


@dataclass(frozen=True)
class IgnoreExpiryReport:
    """Summary of expiring or ended ignore entries under one target tree."""

    entries: tuple[IgnoreExpiryEntry, ...] = ()

    @property
    def lines(self) -> tuple[str, ...]:
        """Rendered lines for each matching entry."""
        return tuple(entry.format_line() for entry in self.entries)

    @property
    def exit_code(self) -> int:
        """Exit 1 when any entry ends within one UTC day or has ended."""
        return 1 if any(entry.is_urgent for entry in self.entries) else 0


def _parse_utc_date(raw: object) -> date | None:
    """Parse an expiry date or timestamp in UTC."""
    if isinstance(raw, datetime):
        return raw.astimezone(UTC).date() if raw.tzinfo else raw.date()
    if isinstance(raw, date):
        return raw
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    try:
        if "T" in text or " " in text:
            parsed = datetime.fromisoformat(text)
            return parsed.astimezone(UTC).date() if parsed.tzinfo else parsed.date()
        return date.fromisoformat(text)
    except ValueError:
        return None


def _extract_issue(raw: object) -> str:
    """Return the first `#<number>` tracking reference, or `none`."""
    if not isinstance(raw, str):
        return "none"
    match = _ISSUE_PATTERN.search(raw)
    return match.group(0) if match is not None else "none"


def _iter_yaml_items(loaded: object) -> list[dict[str, Any]]:
    """Collect ignore entry mappings from Trivy YAML sections or a flat list."""
    if isinstance(loaded, list):
        return [item for item in loaded if isinstance(item, dict)]
    if not isinstance(loaded, dict):
        return []
    items: list[dict[str, Any]] = []
    for section in _YAML_SECTIONS:
        raw_section = loaded.get(section)
        if isinstance(raw_section, list):
            items.extend(item for item in raw_section if isinstance(item, dict))
    return items


def _parse_entry(
    raw_id: object,
    raw_expiry: object,
    raw_reason: object,
    *,
    source: str,
    today: date,
) -> IgnoreExpiryEntry | None:
    """Build one expiring ignore entry when within 3 UTC days or already ended."""
    expires_on = _parse_utc_date(raw_expiry)
    if expires_on is None:
        return None
    days_left = (expires_on - today).days
    if days_left > _WARNING_DAYS:
        return None
    finding_id = str(raw_id or "").strip() or "unknown"
    return IgnoreExpiryEntry(
        finding_id=finding_id,
        expires_on=expires_on,
        issue=_extract_issue(raw_reason),
        source=source,
        days_left=days_left,
    )


def _read_yaml_ignores(path: Path, today: date) -> list[IgnoreExpiryEntry]:
    """Read expiring entries from one YAML ignore file without writing."""
    with path.open(encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle)
    entries: list[IgnoreExpiryEntry] = []
    for item in _iter_yaml_items(loaded):
        entry = _parse_entry(
            item.get("id"),
            item.get("expired_at"),
            item.get("statement"),
            source=path.name,
            today=today,
        )
        if entry is not None:
            entries.append(entry)
    return entries


def _read_osv_ignores(path: Path, today: date) -> list[IgnoreExpiryEntry]:
    """Read expiring entries from `osv-scanner.toml` without writing."""
    with path.open("rb") as handle:
        loaded = tomllib.load(handle)
    ignored = loaded.get("IgnoredVulns")
    if not isinstance(ignored, list):
        return []
    entries: list[IgnoreExpiryEntry] = []
    for item in ignored:
        if not isinstance(item, dict):
            continue
        entry = _parse_entry(
            item.get("id"),
            item.get("effectiveUntil"),
            item.get("reason"),
            source=path.name,
            today=today,
        )
        if entry is not None:
            entries.append(entry)
    return entries


def _uv_audit_list_lines(path: Path) -> list[str]:
    """Return raw lines inside `[tool.uv.audit]` `ignore` / `ignore-until-fixed` arrays."""
    lines: list[str] = []
    in_section = False
    in_list = False
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("[") and not in_list:
            in_section = stripped == "[tool.uv.audit]"
            continue
        if not in_section:
            continue
        if not in_list:
            in_list = bool(_UV_AUDIT_LIST_START_RE.match(stripped)) and "]" not in stripped
            continue
        if stripped.startswith("]"):
            in_list = False
            lines.append("")
            continue
        lines.append(raw_line)
    return lines


def _read_uv_audit_ignores(path: Path, today: date) -> list[IgnoreExpiryEntry]:
    """Read expiring entries from `[tool.uv.audit]` comments in `pyproject.toml` (#10970)."""
    entries: list[IgnoreExpiryEntry] = []
    pending_comments: list[str] = []
    for raw_line in _uv_audit_list_lines(path):
        stripped = raw_line.strip()
        if not stripped:
            pending_comments.clear()
            continue
        if stripped.startswith("#"):
            pending_comments.append(stripped)
            continue
        match = _UV_AUDIT_ENTRY_RE.match(raw_line)
        if match is None:
            continue
        comment_text = " ".join([*pending_comments, match.group(2) or ""]).strip()
        pending_comments.clear()
        exp_match = _UV_AUDIT_EXPIRES_RE.search(comment_text)
        if exp_match is None:
            continue
        entry = _parse_entry(
            match.group(1),
            exp_match.group(1),
            comment_text,
            source=f"{path.name}:tool.uv.audit",
            today=today,
        )
        if entry is not None:
            entries.append(entry)
    return entries


def _ignore_files(root: Path, scanners: Collection[str]) -> list[Path]:
    """Each ignore file of `root` whose scanner is in `scanners`, in the order it is read."""
    paths = [root / name for name, scanner in _IGNORE_FILE_SCANNERS if scanner in scanners]
    paths.extend(
        path
        for path in sorted(root.glob(f"*{_CUSTOM_IGNORE_SUFFIX}"))
        if path.name[: -len(_CUSTOM_IGNORE_SUFFIX)] in scanners
    )
    return [path for path in paths if path.is_file()]


def _read_ignore_file(path: Path, today: date) -> list[IgnoreExpiryEntry]:
    """Read expiring entries from one ignore file, choosing the parser by its suffix."""
    match path.suffix:
        case ".toml":
            return _read_osv_ignores(path, today)
        case _:
            return _read_yaml_ignores(path, today)


def collect_expiring_ignores(
    target: Path, *, scanners: Collection[str], today: date | None = None
) -> tuple[IgnoreExpiryEntry, ...]:
    """Collect ignore entries of the scanners that run, ending within 3 UTC days or ended."""
    root = target.parent if target.is_file() else target
    if not root.is_dir():
        return ()
    ref_today = today if today is not None else datetime.now(UTC).date()
    entries: list[IgnoreExpiryEntry] = []

    for path in _ignore_files(root, scanners):
        entries.extend(_read_ignore_file(path, ref_today))

    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        entries.extend(_read_uv_audit_ignores(pyproject, ref_today))

    entries.sort(key=lambda entry: (entry.expires_on, entry.finding_id, entry.source))
    return tuple(entries)


def evaluate_ignore_expiry(
    target: Path, *, scanners: Collection[str], today: date | None = None
) -> IgnoreExpiryReport:
    """Evaluate expiring ignore entries of the scanners that run under `target`."""
    return IgnoreExpiryReport(
        entries=collect_expiring_ignores(target, scanners=scanners, today=today)
    )


__all__ = [
    "IgnoreExpiryEntry",
    "IgnoreExpiryReport",
    "collect_expiring_ignores",
    "evaluate_ignore_expiry",
]
