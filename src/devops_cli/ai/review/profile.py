"""Where a review's time goes: wall time, LLM calls, tokens and serving backends per stage.

A review is a pipeline of stages (payloads, persona review, verification, reranking, report).
Without a breakdown, a change to gateway weights or models could only be judged by total wall
time, which also moves with the number of candidate findings a run happens to produce. A profile
records each stage, every LLM call made during it and digests of the review prompts and of the
target's conventions the session ran with, and is written next to the session's findings as
`profile.json`.

Calls are observed through the spend ledger, the one place every LLM call passes through with its
tokens and the backend the gateway routed it to. The current stage travels in a context variable,
which asyncio tasks and `asyncio.to_thread` copy into the review's worker threads. Each stage also
has a `review.*` trace span, and the profile's session ID is an attribute of the session's span.

`devops ai review benchmark` reviews the same files several times, collects each run's profile and
summarises them by their medians, since the findings of identical runs vary.
"""

from __future__ import annotations

import statistics
import threading
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from devops_cli.ai.personas import review_prompt_digest
from devops_cli.ai.spend.ledger import observe_llm_calls
from devops_cli.config.constants import (
    CONST_FINISH_REASON_LENGTH,
    CONST_FINISH_REASON_UNKNOWN,
    CONST_REVIEW_PROFILE_FILENAME,
    CONST_SPEND_REQUEST_TYPE_EMBEDDING,
)
from devops_cli.core.repo import own_source_state
from devops_cli.security.tool_executor import ToolRun

BENCHMARKS_DIRNAME = "benchmarks"

_ACTIVE: ContextVar[ReviewProfiler | None] = ContextVar("review_profiler", default=None)
_STAGE: ContextVar[str | None] = ContextVar("review_stage", default=None)
_COLLECTED: ContextVar[list[ReviewProfile] | None] = ContextVar("review_profiles", default=None)


class BackendActivity(BaseModel):
    """How busy one backend was during a stage: how long it served calls, and how many at once."""

    calls: int = 0
    # Time with at least one call in flight; overlapping calls count once.
    busy_seconds: float = 0.0
    # Time summed over calls; above busy_seconds when calls overlapped.
    call_seconds: float = 0.0
    peak_concurrency: int = 0

    @property
    def mean_concurrency(self) -> float:
        """Calls in flight on average while the backend was busy."""
        return self.call_seconds / self.busy_seconds if self.busy_seconds else 0.0


def backend_activity(intervals: list[tuple[float, float]]) -> BackendActivity:
    """Activity from each call's (start, end): busy time is their union, peak their overlap."""
    # An end sorts before a start at the same instant: back-to-back calls do not overlap.
    events = sorted([(start, 1) for start, _ in intervals] + [(end, -1) for _, end in intervals])
    busy, active, peak, since = 0.0, 0, 0, 0.0
    for instant, delta in events:
        if active == 0 and delta == 1:
            since = instant
        active += delta
        peak = max(peak, active)
        if active == 0 and delta == -1:
            busy += instant - since
    return BackendActivity(
        calls=len(intervals),
        busy_seconds=round(busy, 3),
        call_seconds=round(sum(end - start for start, end in intervals), 3),
        peak_concurrency=peak,
    )


class StageProfile(BaseModel):
    """One stage of a review."""

    name: str
    wall_seconds: float = 0.0
    llm_calls: int = 0
    cached_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    # Embedding requests and their input tokens, kept out of the LLM calls and tokens (#1623).
    embedding_calls: int = 0
    embedding_tokens: int = 0
    cost_usd: float = 0.0
    backends: dict[str, int] = Field(default_factory=dict)
    activity: dict[str, BackendActivity] = Field(default_factory=dict)
    # Replies by why the provider says they ended, `unknown` when it did not say.
    finish_reasons: dict[str, int] = Field(default_factory=dict)
    # Replies cut at their token cap (`length`), by serving backend, keyed like `backends`.
    truncated: dict[str, int] = Field(default_factory=dict)

    def busy_share(self, backend: str) -> float:
        """The share of the stage's wall time the backend had a call in flight."""
        activity = self.activity.get(backend)
        if activity is None or not self.wall_seconds:
            return 0.0
        return min(1.0, activity.busy_seconds / self.wall_seconds)


class ReviewProfile(BaseModel):
    """A review's stages, LLM usage and findings."""

    session_id: str
    target: str
    # The review prompts the session started with, so runs of one prompt set can be told apart.
    prompt_digest: str = ""
    # Selected persona lens and the rule id that picked it (`none` and empty when unselected).
    lens: str = "none"
    lens_rule: str = ""
    # The target's conventions (`AGENTS.md` or a peer file) its prompts carried, which
    # the prompt digest does not cover; empty when they carried none.
    conventions_digest: str = ""
    # The digest of the version and the binary digest of each tool that ran: the installed tools
    # whose versions the analysis reads (#4388). Empty when no tool ran.
    tool_versions_digest: str = ""
    # The SHA-256 digest of the OSV offline vulnerability database snapshot used (#1146).
    osv_snapshot_digest: str = ""
    # The SHA-256 digest of the cached Semgrep registry ruleset the review scanned with; empty
    # when it scanned with the rule pack alone (#1144).
    semgrep_registry_digest: str = ""
    # Whether devops-cli's own checkout got a commit or an edit, or its prompts changed, while the
    # review ran, so that its later stages may have run other code or prompts than its earlier ones.
    code_changed_during_run: bool = False
    files: int = 0
    total_wall_seconds: float = 0.0
    llm_calls: int = 0
    cached_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    # Embedding requests and their input tokens, kept out of the LLM calls and tokens (#1623).
    embedding_calls: int = 0
    embedding_tokens: int = 0
    cost_usd: float = 0.0
    candidate_findings: int = 0
    verified_findings: int = 0
    reported_findings: int = 0
    verdict_distributions: dict[str, dict[str, int | float]] = Field(default_factory=dict)
    # How each static analyzer took part: ran, failed, coverage_gap, not installed or no files. A
    # scan that found nothing is clean only for the analyzers that ran.
    static_analyzers: dict[str, str] = Field(default_factory=dict)
    # Why each failed analyzer failed, as review.md says, such as "timed out after 300 s".
    static_analyzer_reasons: dict[str, str] = Field(default_factory=dict)
    # How long each analyzer's scans ran, in seconds, summed over its runs (#1079).
    static_analyzer_seconds: dict[str, float] = Field(default_factory=dict)
    coverage: dict[str, dict[str, str]] = Field(default_factory=dict)
    # The record of each run of a review tool, in the order the runs started: the tool, its version
    # and binary, how it ran, the digests of its config files, ruleset files and targets, and the
    # commit of the tree (#772). `review.md` shows the distinct records with a count.
    tool_runs: list[ToolRun] = Field(default_factory=list)
    partial_context: bool = False
    rejections: dict[str, int] = Field(default_factory=dict)
    stages: list[StageProfile] = Field(default_factory=list)
    models: dict[str, str] = Field(default_factory=dict)
    sampling: dict[str, dict[str, Any]] = Field(default_factory=dict)

    @property
    def truncated_replies(self) -> int:
        """Replies cut at their token cap, whichever backend served them."""
        return sum(s.finish_reasons.get(CONST_FINISH_REASON_LENGTH, 0) for s in self.stages)

    @property
    def seconds_per_candidate(self) -> float | None:
        """Wall time per candidate finding, which scales with verification work."""
        if not self.candidate_findings:
            return None
        return self.total_wall_seconds / self.candidate_findings

    @classmethod
    def load(cls, session_dir: Path) -> ReviewProfile | None:
        """The session's profile; None when it has none or it cannot be read."""
        try:
            return cls.model_validate_json(
                (session_dir / CONST_REVIEW_PROFILE_FILENAME).read_text("utf-8")
            )
        except OSError, ValueError:
            return None


def tool_versions_digest(runs: Iterable[ToolRun]) -> str:
    """The digest of the tool, the version and the binary digest of each run in `runs`: the
    installed tools that the analysis reads, and no pin (#4388). Empty when no tool ran."""
    from devops_cli.ai.run_store import digest

    tools = sorted({(run.tool, run.version, run.binary_sha256) for run in runs})
    return digest(tools) if tools else ""


class ReviewProfiler:
    """Collects stage timings and the LLM calls made during each stage."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started = time.monotonic()
        self._prompt_digest = review_prompt_digest()
        self._own_source_state = own_source_state()
        self._stages: dict[str, StageProfile] = {}
        # Each served call's (start, end) on the monotonic clock, by stage and backend.
        self._intervals: dict[str, dict[str, list[tuple[float, float]]]] = {}
        self._findings = (0, 0, 0)
        self._verdict_distributions: dict[str, dict[str, int | float]] = {}
        self._static_analyzers: dict[str, str] = {}
        self._static_analyzer_reasons: dict[str, str] = {}
        self._static_analyzer_seconds: dict[str, float] = {}
        self._conventions = ""
        self._coverage: dict[str, dict[str, str]] = {}
        self._tool_runs: list[ToolRun] = []
        self._partial_context: bool = False
        self._rejections: dict[str, int] = {}
        self._osv_snapshot_digest: str = ""
        self._semgrep_registry_digest: str = ""
        self._lens: str = "none"
        self._lens_rule: str = ""

    def set_lens(self, lens: str, rule_id: str) -> None:
        """Record the selected persona lens and the rule id that picked it (#4830)."""
        with self._lock:
            self._lens = lens or "none"
            self._lens_rule = rule_id

    def set_osv_snapshot_digest(self, digest: str) -> None:
        """Record the OSV offline database snapshot digest used in review (#1146)."""
        with self._lock:
            self._osv_snapshot_digest = digest

    def set_semgrep_registry_digest(self, digest: str) -> None:
        """Record the digest of the cached registry ruleset Semgrep scanned with (#1144)."""
        with self._lock:
            self._semgrep_registry_digest = digest

    def set_rejections(self, rejections: dict[str, int]) -> None:
        """Set typed candidate rejections."""
        with self._lock:
            self._rejections.update(rejections)

    def observe(self, call: dict[str, Any]) -> None:
        """Credit an LLM call to the stage running in the caller's context.

        A reply served from the response cache is counted apart: no backend did any work for it.
        An embedding request is counted apart too, so it moves no LLM call or token benchmark;
        its cost is part of the stage's cost.
        """
        name = _STAGE.get() or "unstaged"
        with self._lock:
            stage = self._stages.setdefault(name, StageProfile(name=name))
            if call.get("cached"):
                stage.cached_calls += 1
                return
            stage.cost_usd = round(stage.cost_usd + float(call.get("cost_usd") or 0.0), 6)
            if call.get("request_type") == CONST_SPEND_REQUEST_TYPE_EMBEDDING:
                stage.embedding_calls += 1
                stage.embedding_tokens += int(call.get("prompt_tokens") or 0)
                return
            stage.llm_calls += 1
            stage.prompt_tokens += int(call.get("prompt_tokens") or 0)
            stage.completion_tokens += int(call.get("completion_tokens") or 0)
            reason = call.get("finish_reason") or CONST_FINISH_REASON_UNKNOWN
            stage.finish_reasons[reason] = stage.finish_reasons.get(reason, 0) + 1
            served_by = call.get("served_by")
            if served_by:
                self._observe_served_call(stage, served_by, call)

    def _observe_served_call(
        self, stage: StageProfile, served_by: str, call: dict[str, Any]
    ) -> None:
        """Credit a call to the backend that served it; the caller holds the lock."""
        stage.backends[served_by] = stage.backends.get(served_by, 0) + 1
        if call.get("finish_reason") == CONST_FINISH_REASON_LENGTH:
            stage.truncated[served_by] = stage.truncated.get(served_by, 0) + 1
        # Observers run as a call finishes, so it started its duration ago.
        end = time.monotonic()
        duration = max(0.0, float(call.get("duration_seconds") or 0.0))
        by_backend = self._intervals.setdefault(stage.name, {})
        by_backend.setdefault(served_by, []).append((end - duration, end))

    def add_stage_time(self, name: str, seconds: float) -> None:
        with self._lock:
            stage = self._stages.setdefault(name, StageProfile(name=name))
            stage.wall_seconds += seconds

    def set_findings(
        self,
        *,
        candidates: int,
        verified: int,
        reported: int,
        verdict_distributions: dict[str, dict[str, int | float]] | None = None,
    ) -> None:
        self._findings = (candidates, verified, reported)
        if verdict_distributions is not None:
            self._verdict_distributions = dict(verdict_distributions)

    def set_static_analyzers(
        self, states: dict[str, str], reasons: dict[str, str] | None = None
    ) -> None:
        """Record how each static analyzer took part, and why each that failed did."""
        self._static_analyzers = dict(states)
        self._static_analyzer_reasons = dict(reasons or {})

    def add_static_analyzer_seconds(self, name: str, seconds: float) -> None:
        """Add a scan's run time to its analyzer's."""
        with self._lock:
            total = self._static_analyzer_seconds.get(name, 0.0) + seconds
            self._static_analyzer_seconds[name] = total

    def set_conventions(self, conventions: str) -> None:
        """Record the target conventions the review's prompts carry, as they were rendered."""
        self._conventions = conventions

    def set_coverage(self, coverage: dict[str, dict[str, str]]) -> None:
        """Record the coverage matrix per (tool, file)."""
        with self._lock:
            self._coverage = {t: dict(m) for t, m in coverage.items()}

    def set_tool_runs(self, runs: Iterable[ToolRun]) -> None:
        """Record the runs of the review tools, in the order they started."""
        with self._lock:
            self._tool_runs = list(runs)

    def set_partial_context(self, partial_context: bool) -> None:
        """Record whether PR head was unavailable, leaving only partial context."""
        with self._lock:
            self._partial_context = partial_context

    def _own_source_changed(self) -> bool:
        """Whether devops-cli's own checkout or prompts differ from when the review started."""
        if self._own_source_state is not None and own_source_state() != self._own_source_state:
            return True
        return review_prompt_digest() != self._prompt_digest

    def build(self, *, session_id: str, target: str, files: int = 0) -> ReviewProfile:
        """Assemble the profile of everything recorded so far."""
        from devops_cli.ai.run_store import digest, review_setup

        setup = review_setup()
        with self._lock:
            stages = [s.model_copy(deep=True) for s in self._stages.values()]
            intervals = {k: {b: list(v) for b, v in d.items()} for k, d in self._intervals.items()}
            coverage = {t: dict(m) for t, m in self._coverage.items()}
            tool_runs = list(self._tool_runs)
            partial_ctx = self._partial_context
            rejections = dict(self._rejections)
            osv_digest = self._osv_snapshot_digest
            semgrep_registry_digest = self._semgrep_registry_digest
        for stage in stages:
            stage.wall_seconds = max(0.0, round(stage.wall_seconds, 3))
            stage.activity = {
                backend: backend_activity(calls)
                for backend, calls in intervals.get(stage.name, {}).items()
            }
        candidates, verified, reported = self._findings
        return ReviewProfile(
            session_id=session_id,
            target=target,
            prompt_digest=self._prompt_digest,
            lens=self._lens,
            lens_rule=self._lens_rule,
            conventions_digest=digest(self._conventions) if self._conventions else "",
            tool_versions_digest=tool_versions_digest(tool_runs),
            osv_snapshot_digest=osv_digest,
            semgrep_registry_digest=semgrep_registry_digest,
            code_changed_during_run=self._own_source_changed(),
            files=files,
            total_wall_seconds=round(time.monotonic() - self._started, 3),
            llm_calls=sum(s.llm_calls for s in stages),
            cached_calls=sum(s.cached_calls for s in stages),
            prompt_tokens=sum(s.prompt_tokens for s in stages),
            completion_tokens=sum(s.completion_tokens for s in stages),
            embedding_calls=sum(s.embedding_calls for s in stages),
            embedding_tokens=sum(s.embedding_tokens for s in stages),
            cost_usd=round(sum(s.cost_usd for s in stages), 6),
            candidate_findings=candidates,
            verified_findings=verified,
            reported_findings=reported,
            verdict_distributions=dict(self._verdict_distributions),
            static_analyzers=dict(self._static_analyzers),
            static_analyzer_reasons=dict(self._static_analyzer_reasons),
            static_analyzer_seconds={
                name: round(seconds, 3) for name, seconds in self._static_analyzer_seconds.items()
            },
            coverage=coverage,
            tool_runs=tool_runs,
            partial_context=partial_ctx,
            rejections=rejections,
            stages=stages,
            models=setup.get("models", {}),
            sampling=setup.get("sampling", {}),
        )


def active_profiler() -> ReviewProfiler | None:
    """The profiler of the review running in this context, if any."""
    return _ACTIVE.get()


@contextmanager
def profiling() -> Iterator[ReviewProfiler]:
    """Profile the review run inside the block."""
    profiler = ReviewProfiler()
    token = _ACTIVE.set(profiler)
    try:
        with observe_llm_calls(profiler.observe):
            yield profiler
    finally:
        _ACTIVE.reset(token)


@contextmanager
def collect_profiles() -> Iterator[list[ReviewProfile]]:
    """Collect the profile of every review completed inside the block."""
    profiles: list[ReviewProfile] = []
    token = _COLLECTED.set(profiles)
    try:
        yield profiles
    finally:
        _COLLECTED.reset(token)


def report_profile(profile: ReviewProfile) -> None:
    """Hand a completed review's profile to the benchmark collecting profiles, if any."""
    collected = _COLLECTED.get()
    if collected is not None:
        collected.append(profile)


@contextmanager
def review_stage(name: str) -> Iterator[None]:
    """Mark a review stage; a no-op unless a review is being profiled."""
    profiler = _ACTIVE.get()
    if profiler is None:
        yield
        return
    outer = _STAGE.get()
    token = _STAGE.set(name)
    started = time.monotonic()
    try:
        yield
    finally:
        elapsed = time.monotonic() - started
        _STAGE.reset(token)
        profiler.add_stage_time(name, elapsed)
        if outer is not None and outer != name:
            profiler.add_stage_time(outer, -elapsed)


class StageSummary(BaseModel):
    """Medians of one stage across benchmark runs."""

    name: str
    median_wall_seconds: float
    median_llm_calls: float
    median_prompt_tokens: float
    median_completion_tokens: float
    median_cost_usd: float = 0.0
    backends: dict[str, int] = Field(default_factory=dict)
    # Median share of the stage's wall time each backend had a call in flight.
    backend_busy_share: dict[str, float] = Field(default_factory=dict)
    # Most calls any run had in flight at once on each backend.
    backend_peak_concurrency: dict[str, int] = Field(default_factory=dict)


class BenchmarkSummary(BaseModel):
    """Medians across repeated reviews of the same target."""

    target: str = ""
    files: int = 0
    corpus_digest: str = ""
    created_at: str = ""
    runs: int
    median_wall_seconds: float
    median_llm_calls: float
    median_cost_usd: float = 0.0
    median_candidate_findings: float
    median_reported_findings: float
    median_seconds_per_candidate: float | None = None
    # Every state each static analyzer had across the runs; runs that differ show more than one.
    static_analyzers: dict[str, list[str]] = Field(default_factory=dict)
    stages: list[StageSummary] = Field(default_factory=list)
    sessions: list[str] = Field(default_factory=list)

    def write(self, reviews_dir: Path) -> Path:
        """Save the summary under the reviews directory, one file per benchmark."""
        directory = reviews_dir / BENCHMARKS_DIRNAME
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.fromisoformat(self.created_at) if self.created_at else datetime.now(UTC)
        path = directory / f"{stamp.strftime('%Y%m%d-%H%M%S')}.json"
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        return path


def _median(values: list[float]) -> float:
    return round(float(statistics.median(values)), 3) if values else 0.0


def _analyzer_states_across(profiles: list[ReviewProfile]) -> dict[str, list[str]]:
    """The states each static analyzer had across runs, in the order they first appeared."""
    states: dict[str, list[str]] = {}
    for profile in profiles:
        for name, state in profile.static_analyzers.items():
            if state not in states.setdefault(name, []):
                states[name].append(state)
    return states


def summarize_profiles(profiles: list[ReviewProfile]) -> BenchmarkSummary:
    """Summarise repeated reviews by their medians; single runs of a review are noisy."""
    per_candidate = [p.seconds_per_candidate for p in profiles if p.seconds_per_candidate]
    names = list(dict.fromkeys(s.name for p in profiles for s in p.stages))
    stages: list[StageSummary] = []
    for name in names:
        runs = [s for p in profiles for s in p.stages if s.name == name]
        backends: Counter[str] = Counter()
        for stage in runs:
            backends.update(stage.backends)
        active = sorted({b for stage in runs for b in stage.activity})
        busy_share = {b: _median([stage.busy_share(b) for stage in runs]) for b in active}
        peak = {
            b: max(stage.activity[b].peak_concurrency for stage in runs if b in stage.activity)
            for b in active
        }
        stages.append(
            StageSummary(
                name=name,
                median_wall_seconds=_median([s.wall_seconds for s in runs]),
                median_llm_calls=_median([float(s.llm_calls) for s in runs]),
                median_prompt_tokens=_median([float(s.prompt_tokens) for s in runs]),
                median_completion_tokens=_median([float(s.completion_tokens) for s in runs]),
                median_cost_usd=_median([s.cost_usd for s in runs]),
                backends=dict(backends),
                backend_busy_share=busy_share,
                backend_peak_concurrency=peak,
            )
        )
    return BenchmarkSummary(
        target=profiles[0].target if profiles else "",
        files=profiles[0].files if profiles else 0,
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        runs=len(profiles),
        median_wall_seconds=_median([p.total_wall_seconds for p in profiles]),
        median_llm_calls=_median([float(p.llm_calls) for p in profiles]),
        median_cost_usd=_median([p.cost_usd for p in profiles]),
        median_candidate_findings=_median([float(p.candidate_findings) for p in profiles]),
        median_reported_findings=_median([float(p.reported_findings) for p in profiles]),
        median_seconds_per_candidate=_median(per_candidate) if per_candidate else None,
        static_analyzers=_analyzer_states_across(profiles),
        stages=stages,
        sessions=[p.session_id for p in profiles],
    )


__all__ = [
    "BENCHMARKS_DIRNAME",
    "BackendActivity",
    "BenchmarkSummary",
    "ReviewProfile",
    "ReviewProfiler",
    "StageProfile",
    "StageSummary",
    "active_profiler",
    "backend_activity",
    "collect_profiles",
    "profiling",
    "report_profile",
    "review_stage",
    "summarize_profiles",
    "tool_versions_digest",
]
