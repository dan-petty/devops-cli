"""Forward usage-error ledger records from a step's scratch home to job telemetry (#5453)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from pydantic import ValidationError

from devops_cli import __version__
from devops_cli.config.constants import CONST_APP_NAME
from devops_cli.security.sanitizer import mask_secrets
from devops_cli.telemetry.usage_errors import (
    LEDGER_NAME,
    VALUE_PLACEHOLDER,
    UsageCaller,
    UsageErrorRecord,
    emit_usage_record,
    sanitize_cli_name,
)

_IMPLEMENT_AGENT_TOOL: Final = "devops_implement"
_RECORD_FIELDS: Final[frozenset[str]] = frozenset(UsageErrorRecord.model_fields)
_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DrainResult:
    """Counts of emitted and dropped lines from one drain of the scratch ledger."""

    emitted: int = 0
    dropped: int = 0


def home_ledger_path(home: Path) -> Path:
    """Return the usage-error ledger path under a scratch `home` directory."""
    return home / ".local" / "share" / CONST_APP_NAME / LEDGER_NAME


def _sanitize_command_path(command_path: str) -> str:
    return " ".join(sanitize_cli_name(word) or VALUE_PLACEHOLDER for word in command_path.split())


def _sanitize_version(version: str) -> str:
    return version if mask_secrets(version) == version else __version__


def _sanitize_record(record: UsageErrorRecord) -> UsageErrorRecord:
    return record.model_copy(
        update={
            "command_path": _sanitize_command_path(record.command_path),
            "name": sanitize_cli_name(record.name),
            "suggestion": sanitize_cli_name(record.suggestion),
            "caller": UsageCaller.AGENT,
            "agent_tool": _IMPLEMENT_AGENT_TOOL,
            "version": _sanitize_version(record.version),
        }
    )


def _parse_line(raw_line: str) -> UsageErrorRecord | None:
    try:
        payload = json.loads(raw_line)
    except ValueError:
        return None
    if not isinstance(payload, dict) or not set(payload).issubset(_RECORD_FIELDS):
        return None
    try:
        record = UsageErrorRecord.model_validate(payload)
    except ValidationError:
        return None
    return _sanitize_record(record)


def _read_complete_lines(path: Path, offset: int) -> tuple[bytes, int]:
    try:
        size = path.stat().st_size if path.is_file() else -1
    except OSError:
        return b"", 0
    if size <= 0:
        return b"", 0
    start = 0 if size < offset else offset
    if size == start:
        return b"", start
    try:
        with path.open("rb") as handle:
            handle.seek(start)
            chunk = handle.read()
    except OSError:
        return b"", start
    last_newline = chunk.rfind(b"\n")
    if last_newline < 0:
        return b"", start
    complete = chunk[: last_newline + 1]
    return complete, start + len(complete)


@dataclass
class ImplementUsageLedger:
    """Incremental byte-offset drainer for the scratch-home usage-error ledger."""

    offset: int = 0
    emitted: int = 0
    dropped: int = 0
    _path: Path | None = field(default=None, repr=False)

    def drain(self, home: Path | None) -> DrainResult:
        """Read complete new JSON lines under `home`, emit valid records, and count drops."""
        if home is None:
            return DrainResult()
        path = home_ledger_path(home)
        if self._path != path:
            self._path = path
            self.offset = 0
        complete, self.offset = _read_complete_lines(path, self.offset)
        if not complete:
            return DrainResult()

        from devops_cli.telemetry.tracer import flush_tracer

        emitted = 0
        dropped = 0
        for line in complete.decode("utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            record = _parse_line(stripped)
            if record is None:
                dropped += 1
                continue
            emit_usage_record(record, flush=False)
            emitted += 1
        if emitted:
            flush_tracer()
        if dropped:
            _logger.warning("Dropped %d invalid usage-error ledger lines.", dropped)
        self.emitted += emitted
        self.dropped += dropped
        return DrainResult(emitted=emitted, dropped=dropped)


__all__ = ["DrainResult", "ImplementUsageLedger", "home_ledger_path"]
