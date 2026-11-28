"""Parse Renovate file reports and emit dependency freshness gauges (#4911)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from devops_cli.telemetry.instruments import (
    DEPENDENCIES_LIBYEARS,
    DEPENDENCIES_OUTDATED,
    DEPENDENCIES_TRACKED,
    DEPENDENCY_UPDATE_OLDEST_PENDING_SECONDS,
    emit,
)


class RenovateReportError(ValueError):
    """Raised when a Renovate JSON file report is missing or malformed."""


@dataclass(frozen=True)
class ManagerFreshness:
    """Dependency counts and libyear lag for one repository and package manager."""

    repository: str
    manager: str
    outdated: int
    tracked: int
    libyears: float | None


@dataclass(frozen=True)
class RepositoryFreshness:
    """Aggregated freshness metrics parsed from a Renovate file report."""

    managers: tuple[ManagerFreshness, ...]
    oldest_pending_seconds: tuple[tuple[str, float], ...]


def _parse_iso_timestamp(value: Any) -> datetime | None:
    """Parse an ISO-8601 releaseTimestamp into a UTC-aware datetime, if valid."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _require_mapping(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        msg = f"{context}: expected JSON object."
        raise RenovateReportError(msg)
    return value


def _earlier(left: datetime | None, right: datetime | None) -> datetime | None:
    if right is None:
        return left
    if left is None or right < left:
        return right
    return left


def _parse_dep(dep_raw: Any, context: str) -> tuple[bool, datetime | None]:
    dep = _require_mapping(dep_raw, f"{context} dep")
    updates_raw = dep.get("updates")
    if updates_raw is None:
        return False, None
    if not isinstance(updates_raw, list):
        msg = f"{context}.dep.updates must be a list."
        raise RenovateReportError(msg)

    oldest_release: datetime | None = None
    for update_raw in updates_raw:
        if isinstance(update_raw, dict):
            oldest_release = _earlier(
                oldest_release, _parse_iso_timestamp(update_raw.get("releaseTimestamp"))
            )
    return bool(updates_raw), oldest_release


def _parse_manager(
    repo_name: str,
    manager_name: str,
    entries_raw: Any,
    report_path: Path,
) -> tuple[ManagerFreshness, datetime | None]:
    if not isinstance(manager_name, str) or not manager_name:
        msg = f"Invalid Renovate report {report_path}: manager key must be a string."
        raise RenovateReportError(msg)
    if not isinstance(entries_raw, list):
        msg = (
            f"Invalid Renovate report {report_path}: "
            f"'{repo_name}.packageFiles.{manager_name}' must be a list."
        )
        raise RenovateReportError(msg)

    outdated_count = 0
    tracked_count = 0
    libyears_sum = 0.0
    has_libyears = False
    oldest_release: datetime | None = None
    context = f"Invalid Renovate report {report_path}: '{repo_name}.{manager_name}'"

    for entry_raw in entries_raw:
        entry = _require_mapping(entry_raw, f"{context} entry")
        raw_libyears = entry.get("libYears")
        if isinstance(raw_libyears, (int, float)) and not isinstance(raw_libyears, bool):
            libyears_sum += float(raw_libyears)
            has_libyears = True

        deps_raw = entry.get("deps", [])
        if not isinstance(deps_raw, list):
            msg = f"{context}.deps must be a list."
            raise RenovateReportError(msg)

        for dep_raw in deps_raw:
            tracked_count += 1
            is_outdated, dep_oldest = _parse_dep(dep_raw, context)
            outdated_count += int(is_outdated)
            oldest_release = _earlier(oldest_release, dep_oldest)

    return (
        ManagerFreshness(
            repository=repo_name,
            manager=manager_name,
            outdated=outdated_count,
            tracked=tracked_count,
            libyears=libyears_sum if has_libyears else None,
        ),
        oldest_release,
    )


def _parse_repository(
    repo_name: str,
    repo_raw: Any,
    report_path: Path,
    current_time: datetime,
) -> tuple[list[ManagerFreshness], float]:
    if not isinstance(repo_name, str) or not repo_name:
        msg = f"Invalid Renovate report {report_path}: repository key must be a non-empty string."
        raise RenovateReportError(msg)
    repo_data = _require_mapping(
        repo_raw, f"Invalid Renovate report {report_path}: repository '{repo_name}'"
    )
    package_files = _require_mapping(
        repo_data.get("packageFiles", {}),
        f"Invalid Renovate report {report_path}: '{repo_name}.packageFiles'",
    )

    managers: list[ManagerFreshness] = []
    oldest_release: datetime | None = None
    for manager_name, entries_raw in package_files.items():
        row, manager_oldest = _parse_manager(repo_name, manager_name, entries_raw, report_path)
        managers.append(row)
        oldest_release = _earlier(oldest_release, manager_oldest)

    oldest_seconds = (
        max(0.0, (current_time - oldest_release).total_seconds())
        if oldest_release is not None
        else 0.0
    )
    return managers, oldest_seconds


def parse_renovate_report(
    report_path: Path,
    *,
    now: datetime | None = None,
) -> RepositoryFreshness:
    """Read, validate, and aggregate a Renovate `--report-type=file` JSON report."""
    current_time = now.astimezone(UTC) if now is not None else datetime.now(UTC)
    try:
        raw_text = report_path.read_text(encoding="utf-8")
    except OSError as exc:
        msg = f"Failed to read Renovate report {report_path}: {exc}"
        raise RenovateReportError(msg) from exc

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        msg = f"Invalid JSON in Renovate report {report_path}: {exc}"
        raise RenovateReportError(msg) from exc

    root = _require_mapping(payload, f"Invalid Renovate report {report_path}")
    if "repositories" not in root or not isinstance(root["repositories"], dict):
        msg = f"Invalid Renovate report {report_path}: missing 'repositories' mapping."
        raise RenovateReportError(msg)

    manager_rows: list[ManagerFreshness] = []
    oldest_rows: list[tuple[str, float]] = []
    for repo_name, repo_raw in root["repositories"].items():
        repo_managers, oldest_seconds = _parse_repository(
            repo_name, repo_raw, report_path, current_time
        )
        manager_rows.extend(repo_managers)
        oldest_rows.append((repo_name, oldest_seconds))

    return RepositoryFreshness(
        managers=tuple(manager_rows),
        oldest_pending_seconds=tuple(oldest_rows),
    )


def emit_renovate_freshness(
    report_path: Path, *, now: datetime | None = None
) -> RepositoryFreshness:
    """Parse a Renovate report and emit dependency freshness OTLP gauges."""
    freshness = parse_renovate_report(report_path, now=now)
    for row in freshness.managers:
        attrs = {"repository": row.repository, "manager": row.manager}
        emit(DEPENDENCIES_OUTDATED, float(row.outdated), attributes=attrs)
        emit(DEPENDENCIES_TRACKED, float(row.tracked), attributes=attrs)
        if row.libyears is not None:
            emit(DEPENDENCIES_LIBYEARS, float(row.libyears), attributes=attrs)
    for repository, oldest_seconds in freshness.oldest_pending_seconds:
        emit(
            DEPENDENCY_UPDATE_OLDEST_PENDING_SECONDS,
            float(oldest_seconds),
            attributes={"repository": repository},
        )
    return freshness


__all__ = [
    "ManagerFreshness",
    "RenovateReportError",
    "RepositoryFreshness",
    "emit_renovate_freshness",
    "parse_renovate_report",
]
