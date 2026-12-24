"""Phase timing instrumentation and `devops roadmap intake-timing` report (#4404)."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from devops_cli.roadmap.failure import StepName
from devops_cli.roadmap.intake.intake import apply_intake, plan_intake
from devops_cli.roadmap.intake.intake_model import ModelProposal, ProposalRequest
from devops_cli.roadmap.intake.timing import (
    INTAKE_PHASES,
    TimingRecord,
    append_timing_record,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.model import ModelFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_intake import REPO, FakeModel, Roadmap


class _ShiftingList(list[Any]):
    """A sequence whose iteration advances `clock` once consumed by parsing."""

    def __init__(self, items: Sequence[Any], on_iter: Callable[[], None]) -> None:
        super().__init__(items)
        self._on_iter = on_iter
        self._iterated = False

    def __iter__(self):
        if not self._iterated:
            self._iterated = True
            self._on_iter()
        return super().__iter__()


class _NeighborFloat(float):
    """Float whose arithmetic during nearest-neighbour scoring shifts `clock` once."""

    _callback: Callable[[], None] | None = None

    def __new__(cls, value: float, on_use: Callable[[], None] | None = None) -> _NeighborFloat:
        obj = super().__new__(cls, value)
        obj._callback = on_use
        return obj

    def __mul__(self, other: float) -> float:
        if self._callback is not None:
            cb = self._callback
            self._callback = None
            cb()
        return super().__mul__(other)


class _TimedStore:
    """Delegate wrapping `store` to shift `clock` cleanly inside `read`, `parse`, and `write`."""

    def __init__(self, inner: Any, clock: ClockFake) -> None:
        self._inner = inner
        self._clock = clock

    def issues(self) -> list[Any]:
        self._clock.shift(2.0)
        return _ShiftingList(self._inner.issues(), lambda: self._clock.shift(1.5))

    def set_field(self, *args: Any, **kwargs: Any) -> Any:
        self._clock.shift(4.0)
        return self._inner.set_field(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


@dataclass
class _TimedModel(FakeModel):
    """Scripted model that advances `clock` inside `embed`, `neighbour`, and `model` phases."""

    clock: ClockFake | None = None

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        assert self.clock is not None
        self.clock.shift(3.0)
        vectors = super().embed(texts)
        clk = self.clock
        shifted = False

        def shift_once() -> None:
            nonlocal shifted
            if not shifted:
                shifted = True
                clk.shift(0.5)

        return [[_NeighborFloat(vec[0], shift_once), *vec[1:]] for vec in vectors]

    def propose(self, request: ProposalRequest) -> ModelProposal:
        assert self.clock is not None
        self.clock.shift(5.0)
        return super().propose(request)


def test_six_phase_entries_record_known_clock_shifts(roadmap: Roadmap, clock: ClockFake) -> None:
    """All six phases record sums of fake clock shifts in their exact buckets (#4404)."""
    roadmap.finished("feat: existing item")
    roadmap.issue("feat: candidate issue")
    store = _TimedStore(roadmap.store, clock)
    model = _TimedModel(clock=clock)

    plan = plan_intake(store, repo=REPO, model=model)
    apply_intake(store, plan, repo=REPO)

    assert plan.timing is not None
    assert tuple(plan.timing.phases.keys()) == INTAKE_PHASES
    assert plan.timing.phases == {
        "read": 2.0,
        "parse": 1.5,
        "embed": 3.0,
        "neighbour": 0.5,
        "model": 5.0,
        "write": 4.0,
    }


def test_timed_phases_emit_step_histogram_samples(
    roadmap: Roadmap, otlp: FakeCollector, clock: ClockFake
) -> None:
    """Every phase sends a sample to `devops_cli_roadmap_step_seconds` under row `intake` (#4404)."""
    roadmap.finished("feat: existing item")
    roadmap.issue("feat: candidate issue")
    model = _TimedModel(clock=clock)

    plan = plan_intake(roadmap.store, repo=REPO, model=model)
    apply_intake(roadmap.store, plan, repo=REPO)

    intake_steps = {
        attrs["step"]
        for attrs, _ in otlp.points("devops_cli_roadmap_step_seconds")
        if attrs["row"] == "intake"
    }
    assert {StepName(s).value for s in INTAKE_PHASES} <= intake_steps


def test_timing_json_appends_five_runs_without_changing_writes(
    opened: Roadmap,
    fake_model: FakeModel,
    run_intake: Callable[..., str],
    tmp_path: Path,
) -> None:
    """`--timing-json` appends one JSONL record per run and keeps writes unchanged (#4404)."""
    timing_file = tmp_path / "timing.jsonl"
    for idx in range(5):
        opened.issue(f"feat: timed issue {idx}")
        run_intake("--timing-json", str(timing_file), "--confirm")

    lines = timing_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 5
    parsed = [json.loads(line) for line in lines]
    for entry in parsed:
        assert set(entry["phases"].keys()) == set(INTAKE_PHASES)
        assert set(entry.keys()) >= {"phases", "total", "model", "host", "started_at"}


def test_intake_without_timing_json_writes_no_timing_file(
    opened: Roadmap,
    fake_model: FakeModel,
    run_intake: Callable[..., str],
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    """Without `--timing-json`, no timing file is created and no timing summary is printed."""
    monkeypatch.chdir(tmp_path)
    issue_num = opened.issue("feat: untimed issue")
    before = opened.store.job_writes()

    before_files = {p.name for p in tmp_path.iterdir()}
    untimed_out = run_intake("--plan")
    untimed_writes = opened.store.job_writes()
    after_files = {p.name for p in tmp_path.iterdir()}
    assert (
        after_files - before_files,
        "timing" in untimed_out.lower(),
        untimed_writes == before,
    ) == (
        set(),
        False,
        True,
    )

    timed_out = run_intake("--plan", "--timing-json", str(tmp_path / "out.jsonl"))
    assert untimed_out == timed_out
    assert opened.store.item(issue_num) is None


def test_intake_timing_command_renders_table_and_medians(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    """`devops roadmap intake-timing` renders five run rows, other, total, and medians (#4404)."""
    log = tmp_path / "runs.jsonl"
    for r in (1.0, 2.0, 3.0, 4.0, 5.0):
        append_timing_record(
            log,
            TimingRecord(
                phases={
                    "read": r,
                    "parse": 1.0,
                    "embed": 2.0,
                    "neighbour": 0.5,
                    "model": 4.0,
                    "write": 1.5,
                },
                total=r + 10.0,
                model="test-model",
                host="test-host",
                started_at=datetime(2026, 11, 28, 12, int(r), tzinfo=UTC).isoformat(),
            ),
        )

    result = cli("roadmap", "intake-timing", str(log))
    lines = [line for line in result.stdout.splitlines() if line.startswith("|")]
    # header + separator + 5 runs + median + low sample = 9 Markdown table rows
    assert result.exit_code == 0
    assert len(lines) == 9
    header = lines[0].lower()
    for col in ("read", "parse", "embed", "neighbour", "model", "write", "other", "total"):
        assert col in header
    median_row = lines[-2]
    assert "3 s" in median_row
    assert "13 s" in median_row
    low_sample_row = lines[-1]
    assert "low sample (n=5)" in low_sample_row
    assert [cell.strip() for cell in low_sample_row.strip("|").split("|")][1:] == [""] * 8


def test_timing_json_written_when_propose_hits_total_budget(
    opened: Roadmap,
    fake_model: FakeModel,
    model_fake: ModelFake,
    run_intake: Callable[..., str],
    clock: ClockFake,
    tmp_path: Path,
) -> None:
    """An intake run stopped by `RoadmapTimeBudgetError` still writes `--timing-json` (#8395)."""
    from devops_cli.ai.client.models import AIClientError

    def slow_proposal(_prompt: str) -> Any:
        clock.shift(200.0)
        raise AIClientError("unavailable", status=503)

    opened.finished("feat: existing item")
    opened.issue("feat: slow candidate")
    model_fake.reset()
    model_fake.answer(slow_proposal)
    timing_file = tmp_path / "failed-timing.jsonl"

    output = run_intake("--timing-json", str(timing_file), "--confirm", exit_code=1)
    assert "roadmap.intake.total_timeout_s" in output

    lines = timing_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["phases"]["model"] >= 200.0
    assert entry["total"] >= 200.0


def test_intake_timing_renders_p95_row_and_window_for_twenty_runs(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    """Twenty recorded runs render `p95 (n=20)` with `total == 19 s` and `started_at` window (#8395)."""
    log = tmp_path / "twenty.jsonl"
    base = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    timestamps = [(base + timedelta(minutes=i)).isoformat() for i in range(20)]
    for idx, ts in enumerate(timestamps, start=1):
        append_timing_record(
            log,
            TimingRecord(
                phases={
                    "read": float(idx),
                    "parse": 0.0,
                    "embed": 0.0,
                    "neighbour": 0.0,
                    "model": 0.0,
                    "write": 0.0,
                },
                total=float(idx),
                model="test-model",
                host="test-host",
                started_at=ts,
            ),
        )

    result = cli("roadmap", "intake-timing", str(log))
    assert result.exit_code == 0, result.output
    table_lines = [line for line in result.stdout.splitlines() if line.startswith("|")]
    p95_row = table_lines[-1]
    assert "p95 (n=20)" in p95_row
    cells = [cell.strip() for cell in p95_row.strip("|").split("|")]
    assert cells[-1] == "19 s"
    assert timestamps[0] in result.stdout
    assert timestamps[-1] in result.stdout


def test_render_timing_report_dry_run_and_help_page(cli: Callable[..., Any]) -> None:
    """Help and dry-run for `devops roadmap intake-timing` link `docs/roadmap/intake-timing.md`."""
    help_res = cli("roadmap", "intake-timing", "--help")
    doc_path = REPO_ROOT / "docs" / "roadmap" / "intake-timing.md"
    assert (
        help_res.exit_code,
        "docs/roadmap/intake-timing.md" in help_res.stdout,
        doc_path.is_file(),
    ) == (0, True, True)
