"""Phase timing instrumentation and Markdown reporting for `devops roadmap intake` (#4404)."""

from __future__ import annotations

import json
import socket
import statistics
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from devops_cli.core import clock
from devops_cli.roadmap.failure import StepName
from devops_cli.roadmap.step_metrics import observe_step

INTAKE_ROW: Final[str] = "intake"
INTAKE_PHASES: Final[tuple[str, ...]] = ("read", "parse", "embed", "neighbour", "model", "write")


@dataclass
class IntakeTiming:
    """Mutable per-run accumulator of non-overlapping intake phase durations in seconds."""

    phases: dict[str, float] = field(default_factory=lambda: dict.fromkeys(INTAKE_PHASES, 0.0))

    @contextmanager
    def phase(self, name: str, repo: str | None) -> Iterator[None]:
        """Time a phase on `clock.monotonic()` and emit its `ROADMAP_STEP_SECONDS` sample."""
        started = clock.monotonic()
        try:
            with observe_step(repo, INTAKE_ROW, StepName(name)):
                yield
        finally:
            self.phases[name] = self.phases.get(name, 0.0) + max(0.0, clock.monotonic() - started)

    def to_record(
        self, *, total: float, model: str, started_at: datetime | None = None
    ) -> TimingRecord:
        """Build a serialized `TimingRecord` snapshot from the recorded phase durations."""
        when = started_at or datetime.now(UTC)
        return TimingRecord(
            phases={phase: self.phases.get(phase, 0.0) for phase in INTAKE_PHASES},
            total=max(0.0, total),
            model=model,
            host=socket.gethostname(),
            started_at=when.isoformat(),
        )


@dataclass(frozen=True)
class TimingRecord:
    """One timed `devops roadmap intake` run as stored in `--timing-json` JSONL files."""

    phases: dict[str, float]
    total: float
    model: str
    host: str
    started_at: str

    def other(self) -> float:
        """Unattributed elapsed seconds outside the six measured phases."""
        return max(0.0, self.total - sum(self.phases.get(phase, 0.0) for phase in INTAKE_PHASES))

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-serializable representation."""
        return {
            "phases": {phase: self.phases.get(phase, 0.0) for phase in INTAKE_PHASES},
            "total": self.total,
            "model": self.model,
            "host": self.host,
            "started_at": self.started_at,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> TimingRecord:
        """Parse one JSONL line dictionary into a `TimingRecord`."""
        raw_phases = payload.get("phases") or {}
        phases = {phase: float(raw_phases.get(phase, 0.0)) for phase in INTAKE_PHASES}
        return cls(
            phases=phases,
            total=float(payload["total"]),
            model=str(payload.get("model", "")),
            host=str(payload.get("host", "")),
            started_at=str(payload.get("started_at", "")),
        )


def append_timing_record(path: Path, record: TimingRecord) -> None:
    """Append one timed intake run as a JSON line to `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record.to_dict()) + "\n")


def read_timing_records(path: Path) -> list[TimingRecord]:
    """Read timed intake runs from a `--timing-json` JSONL file."""
    records: list[TimingRecord] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line:
            records.append(TimingRecord.from_dict(json.loads(line)))
    return records


def _format_seconds(value: float) -> str:
    """Format duration cleanly: whole seconds as `3 s`, fractional as `3.5 s`."""
    rounded = round(value, 1)
    if rounded.is_integer():
        return f"{int(rounded)} s"
    return f"{rounded:.1f} s"


def render_timing_report(path: Path) -> str:
    """Render a Markdown table of timed intake runs and column medians."""
    records = read_timing_records(path)
    headers = ("run", *INTAKE_PHASES, "other", "total")
    rows: list[list[str]] = []
    for index, record in enumerate(records, start=1):
        phase_cells = [_format_seconds(record.phases[phase]) for phase in INTAKE_PHASES]
        rows.append(
            [
                str(index),
                *phase_cells,
                _format_seconds(record.other()),
                _format_seconds(record.total),
            ]
        )

    if records:
        medians = [
            _format_seconds(statistics.median(r.phases[p] for r in records)) for p in INTAKE_PHASES
        ]
        median_other = _format_seconds(statistics.median(r.other() for r in records))
        median_total = _format_seconds(statistics.median(r.total for r in records))
        rows.append(["median", *medians, median_other, median_total])

    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(row) + " |" for row in rows),
    ]
    return "\n".join(lines)


__all__ = [
    "INTAKE_PHASES",
    "INTAKE_ROW",
    "IntakeTiming",
    "TimingRecord",
    "append_timing_record",
    "read_timing_records",
    "render_timing_report",
]
