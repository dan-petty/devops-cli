"""Tests for weekly project brain upkeep (#4693, ADR 0072 item 6, ADR 0048)."""

from __future__ import annotations

import json

import pytest
import yaml
from pydantic import ValidationError
from typer.testing import CliRunner

from devops_cli.commands.roadmap_brain import brain_app
from devops_cli.config.settings import BrainSignalRow, RoadmapBrainConfig, load_settings
from devops_cli.roadmap import brain_weekly
from devops_cli.roadmap.brain_weekly import (
    INSIGHT_MARKER_PREFIX,
    InsightCandidate,
    PlannedWeeklyProposal,
    entries_key,
    proposal_body,
    resolve_weekly_mode,
    run_aggregate,
    run_improve,
    run_signals,
    run_weekly,
)
from devops_cli.roadmap.project_review.catalog import (
    Catalog,
    CatalogFact,
    ReaderKind,
    Shape,
    load_catalog,
)
from tests.support.paths import REPO_ROOT

REPO = "example-org/project"


class _FakeTier:
    def __init__(self) -> None:
        self.writes: list[tuple[str, str, str]] = []

    def hset(self, key: str, field: str, value: str) -> None:
        self.writes.append((key, field, value))


class _FakeClock:
    def __init__(self, step: float = 1.0) -> None:
        self._now = 0.0
        self._step = step

    def __call__(self) -> float:
        value = self._now
        self._now += self._step
        return value


def test_default_weekly_settings_and_signal_catalog_membership() -> None:
    cfg = load_settings().roadmap.brain
    assert cfg.weekly_mode == "plan"
    assert cfg.weekly_cap_usd == 0.50
    assert cfg.weekly_enrich == 50
    assert cfg.weekly_area_checks == 5
    assert cfg.weekly_proposals == 2
    assert len(cfg.signals) >= 1

    catalog_ids = {fact.id for fact in load_catalog().facts}
    for row in cfg.signals:
        assert row.fact_id in catalog_ids


@pytest.mark.parametrize(
    ("field", "value", "ceiling"),
    [
        ("weekly_proposals", 3, "2"),
        ("weekly_area_checks", 6, "5"),
        ("weekly_enrich", 51, "50"),
        ("weekly_cap_usd", 0.51, "0.5"),
    ],
)
def test_weekly_limit_above_hard_ceiling_fails(
    field: str, value: float | int, ceiling: str
) -> None:
    with pytest.raises(ValidationError, match=ceiling):
        RoadmapBrainConfig(**{field: value})


def test_signal_runner_reads_new_catalog_entry_with_no_code_change() -> None:
    base = load_catalog()
    extra = CatalogFact(
        id="prometheus.fixture_custom_signal",
        reader=ReaderKind.PROMETHEUS,
        section="reliability",
        query="sum(fixture_custom_metric)",
        unit="count",
        definition="Fixture signal",
        shape=Shape.SCALAR,
    )
    catalog = Catalog(
        sections=base.sections,
        readers=base.readers,
        facts=(*base.facts, extra),
        disagreements=base.disagreements,
        colors=base.colors,
    )
    row = BrainSignalRow(fact_id="prometheus.fixture_custom_signal", threshold=2.0, period="7d")

    readings = run_signals(
        [row],
        read_fact=lambda fid, period: (5.0, "ok") if fid == row.fact_id else (None, "skipped"),
        catalog=catalog,
    )

    assert len(readings) == 1
    assert readings[0].value == 5.0
    assert readings[0].status == "ok"
    assert readings[0].over_threshold is True


def test_aggregate_reads_six_signals_grades_outcomes_zero_model_calls_and_time_bound() -> None:
    rows = load_settings().roadmap.brain.signals[:6]
    assert len(rows) == 6
    clock = _FakeClock(step=10.0)
    report = run_aggregate(
        REPO,
        signals=rows,
        read_fact=lambda fid, _period: (1.0, "ok"),
        grades=[{"job": "implement", "grade": 0.9}],
        attempt_evaluations=[{"attempt": "a1", "pass": True}],
        job_outcomes=[{"job": "implement", "outcome": "merged"}],
        clock=clock,
    )

    assert len(report.signals) == 6
    assert report.model_calls == 0
    assert len(report.grades) == 1
    assert len(report.attempt_evaluations) == 1
    assert len(report.job_outcomes) == 1
    assert report.duration_seconds <= 1200.0
    assert report.over_time_bound is False


def test_improve_enforces_enrich_and_area_check_caps() -> None:
    insights = [
        InsightCandidate(
            id=f"i-{i}",
            title=f"Insight {i}",
            members=(f"m-{i}",),
            needs_enrichment=True,
            needs_area_check=(i < 6),
        )
        for i in range(51)
    ]
    report = run_improve(REPO, insights=insights, mode="plan")
    assert report.enriched == 50
    assert report.enriched_cut == 1
    assert report.area_checks == 5
    assert report.area_checks_cut == 1


def test_improve_marker_dedupe_proposal_cap_and_plan_mode(
    caplog: pytest.LogCaptureFixture,
) -> None:
    insights = [
        InsightCandidate(
            id="marked", title="Already filed", members=("a",), qualifies_for_proposal=True
        ),
        InsightCandidate(id="p1", title="First", members=("b",), qualifies_for_proposal=True),
        InsightCandidate(id="p2", title="Second", members=("c",), qualifies_for_proposal=True),
        InsightCandidate(id="p3", title="Third", members=("d",), qualifies_for_proposal=True),
    ]
    writes: list[PlannedWeeklyProposal] = []
    caplog.set_level("INFO")

    report = run_improve(
        REPO,
        insights=insights,
        mode=resolve_weekly_mode(confirm=True, configured="plan"),
        search_marker=lambda marker: marker == f"{INSIGHT_MARKER_PREFIX}marked",
        file_proposal=writes.append,
    )

    assert report.skipped_marked == ("marked",)
    assert [p.insight_id for p in report.planned] == ["p1", "p2"]
    assert report.deferred == ("p3",)
    assert report.proposals_cut == 1
    assert report.filed == ()
    assert writes == []
    assert any("brain weekly improve:" in rec.message for rec in caplog.records)


def test_improve_adr_conflict_declined_budget_cut_and_entries_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    emitted: list[tuple[str, int, dict[str, str]]] = []
    monkeypatch.setattr(
        brain_weekly,
        "emit",
        lambda inst, value, attrs: emitted.append((inst.name, value, dict(attrs))),
    )
    tier = _FakeTier()
    insights = [
        InsightCandidate(
            id="adr-1",
            title="ADR conflict",
            members=("e1",),
            adr_path="docs/adr/0028-example.md",
            qualifies_for_proposal=True,
            counts={"members": 1},
        ),
        InsightCandidate(
            id="dec-1",
            title="Declined insight",
            members=("e2",),
            qualifies_for_proposal=True,
        ),
        InsightCandidate(
            id="ok-2",
            title="Second proposal",
            members=("e3",),
            qualifies_for_proposal=True,
        ),
    ]

    report = run_improve(
        REPO,
        insights=insights,
        mode="on",
        closed_not_planned_ids={"dec-1"},
        tier=tier,
    )

    assert [p.insight_id for p in report.filed] == ["adr-1", "ok-2"]
    assert report.filed[0].labels == ("type/docs",)
    assert "docs/adr/0028-example.md" in report.filed[0].body
    assert report.declined == ("dec-1",)
    assert entries_key(REPO) == f"roadmap:v1:brain-entries:{REPO}"
    assert all(key == entries_key(REPO) for key, _, _ in tier.writes)
    assert all("brain-insights" not in key for key, _, _ in tier.writes)
    assert ("devops_cli_brain_proposals_total", 2, {"outcome": "accepted"}) in emitted

    # Budget cut stops at 0.50 USD ceiling.
    budget_report = run_improve(
        REPO,
        insights=[
            InsightCandidate(id="b1", title="One", members=("m1",), qualifies_for_proposal=True),
            InsightCandidate(id="b2", title="Two", members=("m2",), qualifies_for_proposal=True),
        ],
        mode="on",
        proposal_cost_usd=0.35,
        cap_usd=0.50,
    )
    assert budget_report.budget_cut is True
    assert budget_report.spent_usd <= 0.50
    assert [p.insight_id for p in budget_report.filed] == ["b1"]

    # Declined clears when members change.
    reopened = run_improve(
        REPO,
        insights=[
            InsightCandidate(
                id="dec-1",
                title="Declined insight",
                members=("e2", "e4"),
                declined=True,
                declined_members=("e2",),
                qualifies_for_proposal=True,
            )
        ],
        mode="plan",
    )
    assert reopened.declined == ()
    assert [p.insight_id for p in reopened.planned] == ["dec-1"]

    # Template body holds ids/counts and hidden marker.
    body = proposal_body(insights[0])
    assert "<!-- devops-roadmap-insight:adr-1 -->" in body
    assert "`e1`" in body


def test_weekly_cli_help_and_plan_mode_with_confirm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = CliRunner()
    for sub in ("weekly", "aggregate", "improve"):
        res = runner.invoke(brain_app, [sub, "--help"])
        assert res.exit_code == 0, res.output

    monkeypatch.setattr(
        brain_weekly,
        "load_settings",
        lambda: load_settings().model_copy(
            update={"service": load_settings().service.model_copy(update={"repos": [REPO]})}
        ),
    )
    report = run_weekly(REPO, confirm=True, configured_mode="plan")
    assert report.mode == "plan"
    assert report.improve.filed == ()


def test_weekly_manifests_and_dashboard_panels() -> None:
    cw = yaml.safe_load((REPO_ROOT / "k8s/devops/cronworkflow-brain-weekly.yaml").read_text())
    wt = yaml.safe_load(
        (REPO_ROOT / "k8s/devops/workflowtemplate-roadmap-brain-weekly.yaml").read_text()
    )
    wt_daily = yaml.safe_load(
        (REPO_ROOT / "k8s/devops/workflowtemplate-roadmap-brain.yaml").read_text()
    )
    np = yaml.safe_load(
        (REPO_ROOT / "k8s/devops/networkpolicy-roadmap-brain-prometheus.yaml").read_text()
    )
    assert cw["spec"]["schedules"] == ["30 22 * * 0"]
    assert cw["spec"]["workflowSpec"]["workflowTemplateRef"]["name"] == "roadmap-brain-weekly"
    assert wt["spec"]["entrypoint"] == "brain-weekly"
    assert wt["spec"]["synchronization"]["mutexes"] == [{"name": "brain"}]
    assert wt["spec"]["podMetadata"]["labels"]["app.kubernetes.io/name"] == "devops-cli-job"
    assert wt["spec"]["podMetadata"]["labels"]["app.kubernetes.io/component"] == "roadmap-brain"
    assert wt_daily["spec"]["entrypoint"] == "brain-daily"
    labels = np["spec"]["podSelector"]["matchLabels"]
    assert labels == {
        "app.kubernetes.io/name": "devops-cli-job",
        "app.kubernetes.io/component": "roadmap-brain",
    }
    assert "row" not in labels

    dash = json.loads((REPO_ROOT / "k8s/devops/dashboards/project-brain.json").read_text())
    titles = {panel["title"] for panel in dash["panels"]}
    assert "proposals 30 days" in titles
    assert "brain spend 7 days" in titles


def test_weekly_cli_commands_and_branch_coverage(monkeypatch: pytest.MonkeyPatch) -> None:
    from devops_cli.commands import roadmap_brain

    runner = CliRunner()
    monkeypatch.setattr(roadmap_brain, "_target", lambda repo: repo or REPO)
    monkeypatch.setattr(roadmap_brain, "_skip_scheduled_run_if_paused", lambda _skip: None)

    assert resolve_weekly_mode(confirm=False, configured="on") == "plan"

    # Missing catalog fact and default reader
    missing = run_signals(
        [BrainSignalRow(fact_id="prometheus.does_not_exist")],
        read_fact=lambda _fid, _p: (1.0, "ok"),
    )
    assert missing[0].status == "missing_catalog_fact"
    default_agg = run_aggregate(REPO)
    assert default_agg.to_dict()["task"] == "aggregate"

    # Enrich/area callbacks, area budget cut, and to_dict()
    enriched: list[str] = []
    checked: list[str] = []
    imp = run_improve(
        REPO,
        insights=[
            InsightCandidate(
                id="a1", title="A1", members=("m1",), needs_enrichment=True, needs_area_check=True
            ),
            InsightCandidate(
                id="a2", title="A2", members=("m2",), needs_enrichment=True, needs_area_check=True
            ),
        ],
        mode="plan",
        area_check_cost_usd=0.35,
        cap_usd=0.50,
        enrich_entry=lambda ins: enriched.append(ins.id),
        check_area=lambda ins: checked.append(ins.id),
    )
    assert enriched == ["a1", "a2"]
    assert checked == ["a1"]
    assert imp.budget_cut is True
    assert imp.to_dict()["task"] == "improve"
    assert run_weekly(REPO, confirm=False).to_dict()["task"] == "weekly"

    # CLI commands: dry-run, table, and json for weekly, aggregate, improve
    for sub in ("weekly", "aggregate", "improve"):
        assert runner.invoke(brain_app, [sub, "--repo", REPO, "--dry-run"]).exit_code == 0
        assert runner.invoke(brain_app, [sub, "--repo", REPO, "--format", "table"]).exit_code == 0
        res_json = runner.invoke(brain_app, [sub, "--repo", REPO, "--format", "json"])
        assert res_json.exit_code == 0, res_json.output
        assert json.loads(res_json.output)["task"] == sub
