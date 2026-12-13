"""Tests for Phase B weekly fit of soft-cap values, cuts, and Wilson fix rates (#4871)."""

from __future__ import annotations

import ast
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from devops_cli.roadmap.decision_point import (
    DecisionPoint,
    DecisionRecord,
    Mode,
    OutcomeRecord,
    Resolver,
    ResolverChain,
)
from devops_cli.roadmap.decision_step import Band, Cut, Thresholds
from tests.support.paths import REPO_ROOT

NOW = datetime(2026, 12, 5, 4, 0, tzinfo=UTC)


def _thresholds(
    *,
    step: str = "brain.reference_relevance",
    continue_below: float = 0.5,
    flag_at: float = 0.9,
    pinned: bool = False,
    point_pinned: bool = False,
) -> Thresholds:
    return Thresholds(
        step=step,
        model="typesafe/jev-1.14",
        fitted="2026-11-26",
        cases=0,
        cuts={"off_need": Cut(continue_below=continue_below, flag_at=flag_at, pinned=pinned)},
        pinned=point_pinned,
        report={"source": "default"},
    )


def _labelled_pairs(
    point: str,
    *,
    pos: int,
    neg: int,
    pos_prob: float = 0.85,
    neg_prob: float = 0.25,
    prefix: str = "c",
) -> tuple[list[DecisionRecord], list[OutcomeRecord]]:
    decisions: list[DecisionRecord] = []
    outcomes: list[OutcomeRecord] = []
    for idx in range(neg):
        cid = f"{prefix}-neg-{idx}"
        decisions.append(
            DecisionRecord(
                id=cid,
                point=point,
                subject=str(idx),
                mode=Mode.SHADOW,
                resolver=Resolver.MODEL,
                band=Band.CONTINUE,
                answers={"off_need": neg_prob},
            )
        )
        outcomes.append(OutcomeRecord(id=cid, point=point, must_run=False, weight=1, result="ok"))
    for idx in range(pos):
        cid = f"{prefix}-pos-{idx}"
        decisions.append(
            DecisionRecord(
                id=cid,
                point=point,
                subject=str(idx + neg),
                mode=Mode.SHADOW,
                resolver=Resolver.MODEL,
                band=Band.REVIEW,
                answers={"off_need": pos_prob},
            )
        )
        outcomes.append(OutcomeRecord(id=cid, point=point, must_run=True, weight=1, result="miss"))
    return decisions, outcomes


class _FakePullWriter:
    def __init__(self) -> None:
        self.commits: list[dict[str, Any]] = []
        self.pulls: list[dict[str, Any]] = []
        self.default_branch_pushes: list[str] = []

    def open_pull(
        self,
        *,
        branch: str,
        base: str,
        title: str,
        body: str,
        files: dict[str, str],
    ) -> int:
        if branch == base:
            self.default_branch_pushes.append(branch)
        self.commits.append({"branch": branch, "files": dict(files)})
        pr_num = len(self.pulls) + 1
        self.pulls.append(
            {"number": pr_num, "branch": branch, "base": base, "title": title, "body": body}
        )
        return pr_num


def test_outcome_floor_keeps_default_under_30(caplog: pytest.LogCaptureFixture) -> None:
    """Fewer than 30 labelled outcomes keeps cut values unchanged and logs source=default."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = _thresholds(continue_below=0.5, flag_at=0.9)
    decisions, outcomes = _labelled_pairs("brain.reference_relevance", pos=14, neg=15)

    res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )

    assert res.source == "default"
    assert res.thresholds.cuts["off_need"].continue_below == 0.5
    assert any("source=default" in r.message and "n=29" in r.message for r in caplog.records)


def test_label_floor_keeps_default_when_one_label_below_10(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Forty outcomes with only 9 in must_run keeps source=default."""
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = _thresholds(continue_below=0.5, flag_at=0.9)
    decisions, outcomes = _labelled_pairs("brain.reference_relevance", pos=9, neg=31)

    res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )

    assert res.source == "default"
    assert res.thresholds.cuts["off_need"].continue_below == 0.5
    assert any("source=default" in r.message for r in caplog.records)


def test_held_out_half_failure_keeps_default_and_logs(caplog: pytest.LogCaptureFixture) -> None:
    """When first-half cut misses bar on second half, keeps default and logs held-out result."""
    from devops_cli.roadmap.decision_fit import CutScore, halves
    from devops_cli.roadmap.outcome_fit import fit_point_cuts

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = _thresholds(continue_below=0.5, flag_at=0.9)
    decisions, outcomes = _labelled_pairs("brain.reference_relevance", pos=20, neg=20)
    names = sorted(d.id for d in decisions)
    strata = {d.id: ("1" if o.must_run else "0") for d, o in zip(decisions, outcomes, strict=True)}
    half_a, _half_b = halves(names, strata, seed=0)
    half_a_set = set(half_a)
    adjusted_decisions = [
        d.model_copy(update={"answers": {"off_need": 0.9}})
        if d.id in half_a_set and o.must_run
        else d.model_copy(update={"answers": {"off_need": 0.4}})
        if o.must_run
        else d
        for d, o in zip(decisions, outcomes, strict=True)
    ]

    def _zero_loss(score: CutScore) -> bool:
        return score.lost == 0

    res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        adjusted_decisions,
        outcomes,
        window_days=14,
        bar_fn=_zero_loss,
        today=NOW.date(),
    )

    assert res.source == "default"
    assert res.thresholds.cuts["off_need"].continue_below == 0.5
    assert any("halves_passed=false" in r.message for r in caplog.records)


def test_soft_value_censoring_and_minimum_sample_floor(caplog: pytest.LogCaptureFixture) -> None:
    """Cap-stopped runs enter SurvfuncRight as censored; n < 59 keeps source=default."""
    from devops_cli.roadmap.outcome_fit import SoftCapEntry, SoftRun, fit_soft_value

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    entry = SoftCapEntry(
        signal="stage.ask_seconds",
        job="stage",
        value=728.0,
        default=728.0,
        ceiling=2000.0,
    )

    # Fewer than 59 runs -> default
    short_runs = [SoftRun(value=500.0, cap_stopped=False) for _ in range(58)]
    short_res = fit_soft_value(entry, short_runs, window_days=14)
    assert short_res.source == "default"
    assert short_res.value == 728.0
    assert any("n=58" in r.message and "source=default" in r.message for r in caplog.records)

    # Censored cap-stopped run at lower duration is >= passed-runs-only 0.95 quantile
    passed_only = [SoftRun(value=float(10 + i), cap_stopped=False) for i in range(60)]
    wide_entry = entry.model_copy(update={"value": 70.0, "default": 70.0})
    passed_res = fit_soft_value(wide_entry, passed_only, window_days=14)
    with_censored = [*passed_only, SoftRun(value=25.0, cap_stopped=True)]
    censored_res = fit_soft_value(wide_entry, with_censored, window_days=14)
    assert censored_res.value >= passed_res.value
    assert censored_res.source == "fitted"


def test_per_run_clamp_limits_jump_to_25_percent(caplog: pytest.LogCaptureFixture) -> None:
    """A 60% jump clamps to previous * 1.25 and writes a clamp log line."""
    from devops_cli.roadmap.outcome_fit import SoftCapEntry, SoftRun, fit_soft_value

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    entry = SoftCapEntry(
        signal="stage.ask_seconds",
        job="stage",
        value=100.0,
        default=100.0,
        ceiling=500.0,
    )
    runs = [SoftRun(value=160.0, cap_stopped=False) for _ in range(60)]

    res = fit_soft_value(entry, runs, window_days=14)

    assert res.value == pytest.approx(125.0)
    assert res.clamped is True
    assert any("clamped" in r.message for r in caplog.records)


def test_pinned_value_wins_for_cut_and_soft_cap(caplog: pytest.LogCaptureFixture) -> None:
    """A pinned setting keeps its exact value and writes source=pinned to the log."""
    from devops_cli.roadmap.outcome_fit import SoftCapEntry, SoftRun, fit_point_cuts, fit_soft_value

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    prev = _thresholds(continue_below=0.45, flag_at=0.88, pinned=True)
    decisions, outcomes = _labelled_pairs("brain.reference_relevance", pos=20, neg=20)
    cut_res = fit_point_cuts(
        "brain.reference_relevance",
        prev,
        decisions,
        outcomes,
        window_days=14,
        today=NOW.date(),
    )
    assert cut_res.source == "pinned"
    assert cut_res.thresholds.cuts["off_need"].continue_below == 0.45

    entry = SoftCapEntry(
        signal="implement.repair_rounds",
        job="implement",
        value=3.0,
        default=3.0,
        ceiling=12.0,
        pinned=True,
    )
    soft_res = fit_soft_value(entry, [SoftRun(value=5.0) for _ in range(65)], window_days=14)
    assert soft_res.source == "pinned"
    assert soft_res.value == 3.0
    assert any("source=pinned" in r.message for r in caplog.records)


def test_wilson_fix_rate_matches_22_of_25_and_uses_only_job_grade_wilson() -> None:
    """22/25 refits to point=0.88, interval=[0.70, 0.96] using job_grade.wilson_interval only."""
    from devops_cli.roadmap.outcome_fit import CodeOutcome, refit_fix_rates

    rates = refit_fix_rates([CodeOutcome(code="no_tool", fixes=22, attempts=25)])
    rate = rates["no_tool"]
    assert rate.point == pytest.approx(0.88)
    assert rate.lower == pytest.approx(0.70)
    assert rate.upper == pytest.approx(0.96)

    # Source check: outcome_fit.py calls job_grade.wilson_interval and defines no second wilson fn
    src_path = REPO_ROOT / "src" / "devops_cli" / "roadmap" / "outcome_fit.py"
    source = src_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(src_path))
    wilson_defs = [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and "wilson" in node.name.lower()
    ]
    assert wilson_defs == []
    assert "from devops_cli.roadmap.job_grade import" in source
    assert "wilson_interval" in source


def test_hard_ceiling_stays_reviewed_and_pr_proposes_new_ceiling(tmp_path: Path) -> None:
    """Fitted value above reviewed ceiling keeps ceiling in JSON and proposes it in PR body."""
    from devops_cli.roadmap.outcome_fit import (
        JobOutcomeData,
        SoftCapDefaults,
        SoftCapEntry,
        SoftRun,
        run_weekly_outcome_fit,
    )

    defaults_path = tmp_path / "soft_cap_defaults.json"
    entry = SoftCapEntry(
        signal="implement.repair_rounds",
        job="implement",
        value=9.0,
        default=3.0,
        ceiling=10.0,
    )
    defaults_path.write_text(
        SoftCapDefaults(signals={"implement.repair_rounds": entry}).model_dump_json(indent=2),
        encoding="utf-8",
    )
    writer = _FakePullWriter()

    report = run_weekly_outcome_fit(
        jobs={
            "implement": JobOutcomeData(
                attempts=50,
                successes=42,
                first_pass=40,
                soft_runs={"implement.repair_rounds": [SoftRun(value=15.0) for _ in range(60)]},
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={},
        pull_writer=writer,
        repo="acme/widgets",
        now=NOW,
    )

    saved = SoftCapDefaults.model_validate_json(defaults_path.read_text(encoding="utf-8"))
    assert saved.signals["implement.repair_rounds"].value == pytest.approx(10.0)
    assert saved.signals["implement.repair_rounds"].ceiling == pytest.approx(10.0)
    assert report.proposed_ceilings["implement.repair_rounds"] > 10.0
    assert len(writer.pulls) == 1
    assert "11.25" in writer.pulls[0]["body"] or "ceiling" in writer.pulls[0]["body"].lower()


def test_grade_70_skips_fit_and_grade_80_opens_pr_at_last_value(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Grade 70 opens 0 PRs and sets rule mode at last values; Grade 80 fits and opens 1 PR."""
    from devops_cli.roadmap.outcome_fit import (
        JobOutcomeData,
        SoftCapDefaults,
        run_weekly_outcome_fit,
    )

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    cuts_path = tmp_path / "reference_relevance_cuts.json"
    cuts_path.write_text(_thresholds().model_dump_json(indent=2), encoding="utf-8")
    defaults_path = tmp_path / "soft_cap_defaults.json"
    defaults_path.write_text(
        SoftCapDefaults(signals={}).model_dump_json(indent=2), encoding="utf-8"
    )

    # 1. Under 80% (70%) -> no PR and log message
    writer_low = _FakePullWriter()
    decisions, outcomes = _labelled_pairs("brain.reference_relevance", pos=20, neg=20)
    res_low = run_weekly_outcome_fit(
        jobs={
            "brain": JobOutcomeData(
                attempts=40,
                successes=28,
                first_pass=28,
                decisions_14d=decisions,
                outcomes_14d=outcomes,
                point_jobs=("brain.reference_relevance",),
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={"brain.reference_relevance": cuts_path},
        pull_writer=writer_low,
        repo="acme/widgets",
        now=NOW,
    )
    assert res_low.pull_number is None
    assert writer_low.pulls == []
    assert any("under" in r.message.lower() and "80" in r.message for r in caplog.records)

    # 2. Holds 80% (32/40 = 80%) -> fits cut and opens PR without touching default branch
    writer_ok = _FakePullWriter()
    res_ok = run_weekly_outcome_fit(
        jobs={
            "brain": JobOutcomeData(
                attempts=40,
                successes=32,
                first_pass=32,
                decisions_14d=decisions,
                outcomes_14d=outcomes,
                point_jobs=("brain.reference_relevance",),
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={"brain.reference_relevance": cuts_path},
        pull_writer=writer_ok,
        repo="acme/widgets",
        now=NOW,
    )
    assert res_ok.pull_number == 1
    assert len(writer_ok.pulls) == 1
    assert writer_ok.default_branch_pushes == []
    fitted = Thresholds.load(cuts_path)
    last_cut = fitted.cuts["off_need"].continue_below
    assert last_cut != 0.5

    # 3. Grade drops from 80 to 70 between runs -> keeps last value and recommends rule mode
    writer_lost = _FakePullWriter()
    res_lost = run_weekly_outcome_fit(
        jobs={
            "brain": JobOutcomeData(
                attempts=40,
                successes=28,
                first_pass=28,
                decisions_14d=decisions,
                outcomes_14d=outcomes,
                point_jobs=("brain.reference_relevance",),
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={"brain.reference_relevance": cuts_path},
        pull_writer=writer_lost,
        repo="acme/widgets",
        now=NOW,
    )
    assert res_lost.pull_number is None
    assert Thresholds.load(cuts_path).cuts["off_need"].continue_below == last_cut
    assert res_lost.point_modes["brain.reference_relevance"] == Mode.RULE
    point = DecisionPoint(
        name="brain.reference_relevance",
        questions={},
        evidence=lambda g: dict(g),
        bands={Band.CONTINUE: "ok", Band.REVIEW: "rev", Band.FLAG: "flag"},
        cuts=cuts_path,
        rule=lambda g: Band.CONTINUE if g.get("ok") else Band.REVIEW,
        asks_model=False,
    )
    chain = ResolverChain(point, res_lost.point_modes["brain.reference_relevance"])
    rec = chain.decide({"ok": True}, subject="1")
    assert rec.resolver is Resolver.RULE
    assert rec.band is Band.CONTINUE


def test_window_widening_to_28d_and_line_join(caplog: pytest.LogCaptureFixture) -> None:
    """Join parses log lines, pairs attempts by id, and widens 14d->28d when <30 outcomes."""
    from devops_cli.roadmap.outcome_fit import join_log_lines, select_window_records

    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.outcome_fit")
    d14, o14 = _labelled_pairs("brain.reference_relevance", pos=10, neg=10, prefix="w14")
    d28, o28 = _labelled_pairs("brain.reference_relevance", pos=20, neg=20, prefix="w28")

    joined = join_log_lines([d.line() for d in d14[:1]], [o.line() for o in o14[:1]])
    assert len(joined.cases) == 1

    window_days, selected_d, selected_o = select_window_records(d14, o14, d28, o28)
    assert window_days == 28
    assert len(selected_d) == 40
    assert len(selected_o) == 40


def test_soft_cap_defaults_file_matches_repository_defaults() -> None:
    """Repository soft_cap_defaults.json parses and matches reviewed defaults."""
    from devops_cli.config.defaults import (
        DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS,
        DEFAULT_ROADMAP_FIX_CONFLICT_HARD_CAP,
        DEFAULT_ROADMAP_FIX_CONFLICT_SOFT_CAP,
    )
    from devops_cli.roadmap.outcome_fit import SOFT_CAP_DEFAULTS_FILE, SoftCapDefaults

    data = json.loads(SOFT_CAP_DEFAULTS_FILE.read_text(encoding="utf-8"))
    parsed = SoftCapDefaults.model_validate(data)
    assert parsed.signals["implement.repair_rounds"].default == float(
        DEFAULT_ROADMAP_FIX_CHECKS_SOFT_CAP_ROUNDS
    )
    assert parsed.signals["fix_conflict.soft_cap_rounds"].default == float(
        DEFAULT_ROADMAP_FIX_CONFLICT_SOFT_CAP
    )
    assert parsed.signals["fix_conflict.soft_cap_rounds"].ceiling == float(
        DEFAULT_ROADMAP_FIX_CONFLICT_HARD_CAP
    )


def test_downward_clamp_and_existing_open_pr_update() -> None:
    """Downward clamp limits drops to 25% and GitHubPullWriter updates an existing open PR."""
    from types import SimpleNamespace

    from devops_cli.roadmap.outcome_fit import (
        GitHubPullWriter,
        SoftCapEntry,
        SoftRun,
        fit_soft_value,
    )

    entry = SoftCapEntry(
        signal="stage.ask_seconds",
        job="stage",
        value=200.0,
        default=200.0,
        ceiling=1000.0,
    )
    down = fit_soft_value(entry, [SoftRun(value=50.0) for _ in range(60)], window_days=14)
    assert down.value == pytest.approx(150.0)
    assert down.clamped is True

    class _ExistingSession:
        def rest(self, method: str, path: str, body: Any = None) -> Any:
            if path.endswith("/git/ref/heads/main"):
                return {"object": {"sha": "base123"}}
            if path.endswith("/git/commits/base123"):
                return {"tree": {"sha": "tree123"}}
            if path.endswith("/git/trees"):
                return {"sha": "newtree123"}
            if path.endswith("/git/commits"):
                return {"sha": "newcommit123"}
            return {}

    class _ExistingClient:
        def __init__(self) -> None:
            self.updated: list[int] = []

        def find_open_pull(self, repo: str, *, head: str, base: str | None = None) -> Any:
            return SimpleNamespace(number=99)

        def create_draft_pull(self, *a: Any, **kw: Any) -> Any:
            raise AssertionError("should update existing PR")

        def update_pull(self, repo: str, number: int, *, title: str, body: str) -> None:
            self.updated.append(number)

    client_existing = _ExistingClient()
    writer_existing = GitHubPullWriter(_ExistingSession(), client_existing, "acme/widgets")  # type: ignore[arg-type]
    assert (
        writer_existing.open_pull(
            branch="chore/outcome-fit-2026-12-05",
            base="main",
            title="t",
            body="b",
            files={"a": "b"},
        )
        == 99
    )
    assert client_existing.updated == [99]


def test_github_pull_writer_branches_and_updates_alternatives_fix_rates(tmp_path: Path) -> None:
    """GitHubPullWriter commits to a topic branch via draft PR, and fix_rates persist in cuts JSON."""
    from types import SimpleNamespace

    from devops_cli.exceptions import GitHubNotFoundError, ValidationError
    from devops_cli.roadmap.outcome_fit import (
        CodeOutcome,
        GitHubPullWriter,
        JobOutcomeData,
        SoftCapDefaults,
        run_weekly_outcome_fit,
    )

    alt_cuts = tmp_path / "alternatives_cuts.json"
    alt_cuts.write_text(
        json.dumps(
            {
                "step": "alternatives.reply_fixable",
                "model": "rule",
                "fitted": "2026-11-15",
                "cases": 7,
                "cuts": {},
                "report": {"fixable_codes": ["no_tool"]},
            }
        ),
        encoding="utf-8",
    )
    defaults_path = tmp_path / "soft_cap_defaults.json"
    defaults_path.write_text(
        SoftCapDefaults(signals={}).model_dump_json(indent=2), encoding="utf-8"
    )

    class _FakeSession:
        def rest(self, method: str, path: str, body: Any = None) -> Any:
            if path.endswith("/git/ref/heads/main"):
                return {"object": {"sha": "base123"}}
            if path.endswith("/git/commits/base123"):
                return {"tree": {"sha": "tree123"}}
            if path.endswith("/git/trees"):
                return {"sha": "newtree123"}
            if path.endswith("/git/commits"):
                return {"sha": "newcommit123"}
            if "/git/ref/heads/chore/" in path:
                raise GitHubNotFoundError("missing ref")
            return {}

    class _FakeClient:
        def find_open_pull(self, repo: str, *, head: str, base: str | None = None) -> Any:
            return None

        def create_draft_pull(
            self, repo: str, *, title: str, body: str, head: str, base: str
        ) -> Any:
            return SimpleNamespace(number=42)

        def update_pull(self, *a: Any, **kw: Any) -> None:
            raise AssertionError("unexpected update")

    writer_new = GitHubPullWriter(_FakeSession(), _FakeClient(), "acme/widgets")  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="Refusing to push"):
        writer_new.open_pull(branch="main", base="main", title="t", body="b", files={})

    res = run_weekly_outcome_fit(
        jobs={
            "alternatives": JobOutcomeData(
                attempts=40,
                successes=35,
                code_outcomes=(CodeOutcome(code="no_tool", fixes=22, attempts=25),),
            )
        },
        soft_cap_defaults_path=defaults_path,
        cuts_paths={"alternatives.reply_fixable": alt_cuts},
        pull_writer=writer_new,
        repo="acme/widgets",
        now=NOW,
    )
    assert res.pull_number == 42
    saved_alt = json.loads(alt_cuts.read_text(encoding="utf-8"))
    assert saved_alt["report"]["fix_rates"]["no_tool"]["point"] == pytest.approx(0.88)
