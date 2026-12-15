"""Age-bounded cleanup for `.data/agent/scratch` entries (#9999)."""

from __future__ import annotations

import os
import re
import shutil
import time
from pathlib import Path
from typing import Final

from devops_cli.exceptions.validation import ValidationError
from devops_cli.git.worktree_inventory import (
    WorktreePruneItem,
    WorktreePruneReport,
    directory_size,
)

_AGE_PATTERN: Final = re.compile(r"^(?P<value>\d+)(?P<unit>[dhms])$")
_UNIT_SECONDS: Final[dict[str, float]] = {
    "s": 1.0,
    "m": 60.0,
    "h": 3600.0,
    "d": 86400.0,
}


def parse_scratch_max_age(text: str) -> float:
    """Parse a positive duration such as `7d`, `14d`, `24h`, `30m`, or `60s` into seconds."""
    cleaned = text.strip().lower()
    match = _AGE_PATTERN.match(cleaned)
    if match is None:
        raise ValidationError(
            f"Invalid --scratch-max-age value {text!r}; use a positive duration such as 7d, 14d, or 24h."
        )
    value = int(match.group("value"))
    if value <= 0:
        raise ValidationError(
            f"Invalid --scratch-max-age value {text!r}; duration must be greater than zero."
        )
    return float(value) * _UNIT_SECONDS[match.group("unit")]


def _entry_size(entry: os.DirEntry[str], stat_result: os.stat_result) -> int:
    if entry.is_dir(follow_symlinks=False):
        return directory_size(Path(entry.path))
    return stat_result.st_size


def _remove_entry(entry: os.DirEntry[str]) -> str | None:
    try:
        if entry.is_dir(follow_symlinks=False):
            shutil.rmtree(entry.path)
        else:
            os.unlink(entry.path)
    except OSError as exc:
        return str(exc)
    return None


def prune_scratch(
    repo_root: Path,
    *,
    max_age_seconds: float,
    age_label: str,
    agent_root: Path | None = None,
    confirm: bool = False,
    now: float | None = None,
) -> list[WorktreePruneItem]:
    """Preview or remove entries under `<agent_root>/scratch` older than `max_age_seconds`.

    Defaults `agent_root` to `<repo_root>/.data/agent` and refuses any path outside `agent_root`.
    """
    resolved_agent = (
        (repo_root / ".data" / "agent").resolve() if agent_root is None else agent_root.resolve()
    )
    scratch_dir = (resolved_agent / "scratch").resolve()
    if not scratch_dir.is_relative_to(resolved_agent) or scratch_dir == resolved_agent:
        return []
    if not scratch_dir.is_dir():
        return []

    cutoff = (time.time() if now is None else now) - max_age_seconds
    items: list[WorktreePruneItem] = []
    with os.scandir(scratch_dir) as entries:
        ordered = sorted(entries, key=lambda e: e.name)

    for entry in ordered:
        entry_path = Path(entry.path)
        if entry_path.parent.resolve() != scratch_dir:
            continue
        try:
            st = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        if st.st_mtime >= cutoff:
            continue
        size = _entry_size(entry, st)
        if not confirm:
            items.append(
                WorktreePruneItem(
                    path=str(entry_path),
                    status="would remove",
                    reason=f"scratch older than {age_label}",
                    size_bytes=size,
                )
            )
            continue
        error = _remove_entry(entry)
        if error is None:
            items.append(WorktreePruneItem(path=str(entry_path), status="removed", size_bytes=size))
        else:
            items.append(WorktreePruneItem(path=str(entry_path), status="failed", reason=error))
    return items


def merge_scratch_into_report(
    report: WorktreePruneReport, scratch_items: list[WorktreePruneItem]
) -> WorktreePruneReport:
    """Append scratch prune outcomes into a `WorktreePruneReport`."""
    if not scratch_items:
        return report
    combined = [*report.items, *scratch_items]
    return WorktreePruneReport(
        removed_count=sum(1 for item in combined if item.status == "removed"),
        refused_count=sum(1 for item in combined if item.status == "refused"),
        failed_count=sum(1 for item in combined if item.status == "failed"),
        total_bytes=sum(
            item.size_bytes or 0 for item in combined if item.status in {"removed", "would remove"}
        ),
        items=combined,
        requests=list(report.requests),
    )


__all__ = ["merge_scratch_into_report", "parse_scratch_max_age", "prune_scratch"]
