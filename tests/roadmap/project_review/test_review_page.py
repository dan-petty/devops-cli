"""HTML page rendering tests for project review reports (#4720)."""

from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest

from devops_cli.design import SERIES_DASHES
from devops_cli.roadmap.project_review.assets import (
    CHART_JS_REL_PATH,
    UI_CSS_REL_PATH,
    UI_JS_REL_PATH,
)
from devops_cli.roadmap.project_review.data import (
    Collection,
    Disagreement,
    Fact,
    FactStatus,
    MetricHistoryDelta,
    MetricTrendPoint,
    ReviewData,
    ReviewHistory,
    ReviewWindow,
    SelfImprovementReview,
    WindowKind,
)
from devops_cli.roadmap.project_review.page import (
    _si_config_limit_charts,
    page_figures,
    render_review_page,
)

_HEX_COLOR_RE = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b")
_ABS_URL_RE = re.compile(r"(?:https?:)?//", re.IGNORECASE)
_TEMPLATE_PATH = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "devops_cli"
    / "roadmap"
    / "project_review"
    / "templates"
    / "review.html.j2"
)


@dataclass
class _FigureStats:
    fact_id: str | None
    svgs: int = 0
    canvases: int = 0
    details: int = 0
    figcaption: str = ""


class _PageInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.viewport_metas: list[dict[str, str | None]] = []
        self.scripts: int = 0
        self.script_srcs: list[str] = []
        self.url_attrs: list[str] = []
        self.titles: list[str] = []
        self.styles: list[str] = []
        self.figures: list[_FigureStats] = []
        self._in_title = False
        self._in_style = False
        self._current_figure: _FigureStats | None = None
        self._in_figcaption = False
        self._figcaption_parts: list[str] = []

    def _record_url_attrs(self, attr_map: dict[str, str | None]) -> None:
        for key in ("href", "src", "action", "poster"):
            val = attr_map.get(key)
            if val is not None:
                self.url_attrs.append(val)

    def _handle_figure_child(self, tag: str) -> None:
        assert self._current_figure is not None
        if tag == "svg":
            self._current_figure.svgs += 1
        elif tag == "canvas":
            self._current_figure.canvases += 1
        elif tag == "details":
            self._current_figure.details += 1
        elif tag == "figcaption":
            self._in_figcaption = True
            self._figcaption_parts.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        self._record_url_attrs(attr_map)
        if tag == "meta" and attr_map.get("name") == "viewport":
            self.viewport_metas.append(attr_map)
        elif tag == "script":
            self.scripts += 1
            if attr_map.get("src"):
                self.script_srcs.append(str(attr_map["src"]))
        elif tag == "title" and self._current_figure is None:
            self._in_title = True
        elif tag == "style":
            self._in_style = True
        elif tag == "figure":
            self._current_figure = _FigureStats(fact_id=attr_map.get("data-fact-id"))
        elif self._current_figure is not None:
            self._handle_figure_child(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "style":
            self._in_style = False
        elif tag == "figcaption" and self._current_figure is not None:
            self._in_figcaption = False
            self._current_figure.figcaption = "".join(self._figcaption_parts).strip()
        elif tag == "figure" and self._current_figure is not None:
            self.figures.append(self._current_figure)
            self._current_figure = None

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.titles.append(data)
        elif self._in_style:
            self.styles.append(data)
        elif self._in_figcaption:
            self._figcaption_parts.append(data)


def _inspect(html_text: str) -> _PageInspector:
    parser = _PageInspector()
    parser.feed(html_text)
    parser.close()
    return parser


def _review_data(kind: WindowKind = WindowKind.PERIOD) -> ReviewData:
    start = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    end = start + timedelta(days=7)
    window = ReviewWindow(
        kind=kind,
        id=f"win-{kind.value}",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=start,
        end=end,
        previous_id=None,
    )
    facts = [
        Fact(
            id="listing.issues_opened",
            section="activity",
            value=9,
            unit="issues",
            n=None,
            source="listing",
            query="repos/{repo}/issues?state=all",
            definition="Issues opened in the window.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="listing.issues_closed",
            section="activity",
            value={"completed": 3, "not_planned": 1},
            unit="issues",
            n=4,
            source="listing",
            query="repos/{repo}/issues?state=all",
            definition="Issues closed in the window.",
            read_at=end,
            status=FactStatus.OK,
        ),
        Fact(
            id="git.commit_types",
            section="changes",
            value={"feat": 5, "fix": 4, "docs": 3, "refactor": 2, "test": 1},
            unit="commits",
            n=15,
            source="git",
            query="git log",
            definition="Commits by type in the window.",
            read_at=end,
            status=FactStatus.OK,
        ),
    ]
    return ReviewData(
        repo="example/project",
        window=window,
        facts=facts,
        disagreements=[],
        collection=Collection(reads={"listing": 1}, seconds=0.5),
    )


@pytest.mark.parametrize("kind", [WindowKind.VERSION, WindowKind.WEEK, WindowKind.PERIOD])
def test_page_holds_one_viewport_meta_and_hummingbird_vue_assets(kind: WindowKind) -> None:
    """Every window kind renders one viewport meta, relative Hummingbird/Vue/OpenUI assets, and escaped title."""
    pytest.importorskip("vl_convert")
    data = _review_data(kind)

    html_text = render_review_page(data, title="Review < v2")
    doc = _inspect(html_text)

    assert len(doc.viewport_metas) == 1
    styles_text = "".join(doc.styles)
    assert "padding-inline:" in styles_text
    assert UI_CSS_REL_PATH in html_text
    assert "<title>Review &lt; v2</title>" in html_text
    assert doc.scripts == 4
    assert any(CHART_JS_REL_PATH in src for src in doc.script_srcs)
    assert any(UI_JS_REL_PATH in src for src in doc.script_srcs)
    assert all(not _ABS_URL_RE.search(url) for url in doc.url_attrs)
    fact_figs = [fig for fig in doc.figures if fig.fact_id is not None]
    assert len(fact_figs) == 2
    for fig in fact_figs:
        assert fig.details == 1
        assert "n=" in fig.figcaption
        assert data.window.id not in fig.figcaption


def test_fact_with_no_sample_size_gets_no_figure() -> None:
    """A fact with `n=None` stays in its section summary table and gets no caption, SVG, or table view."""
    pytest.importorskip("vl_convert")
    data = _review_data(WindowKind.PERIOD)

    figures = page_figures(data)
    html_text = render_review_page(data)
    doc = _inspect(html_text)

    assert [f.fact_id for f in figures] == ["listing.issues_closed", "git.commit_types"]
    assert all(fig.fact_id != "listing.issues_opened" for fig in doc.figures)
    assert "listing.issues_opened" in html_text


def test_table_figure_holds_no_svg() -> None:
    """A figure with `n < 5` renders as a `<details>` table view with zero `<svg>` elements."""
    pytest.importorskip("vl_convert")
    data = _review_data(WindowKind.PERIOD)

    html_text = render_review_page(data)
    doc = _inspect(html_text)

    table_figs = [fig for fig in doc.figures if fig.fact_id == "listing.issues_closed"]
    assert len(table_figs) == 1
    assert table_figs[0].svgs == 0
    assert table_figs[0].details == 1


def test_template_has_no_hex_color_literal_and_seven_day_page_fits_budget() -> None:
    """The review Jinja2 template holds no hex color literals and a 7-day page is <= 1,200,000 bytes."""
    pytest.importorskip("vl_convert")
    template_text = _TEMPLATE_PATH.read_text(encoding="utf-8")
    assert _HEX_COLOR_RE.findall(template_text) == []

    data = _review_data(WindowKind.PERIOD)
    html_text = render_review_page(data)
    assert len(html_text.encode("utf-8")) <= 1_200_000


def test_page_renders_wide_time_series_nested_mappings_and_non_ok_facts() -> None:
    """Time-series, nested mappings, scalar facts, and skipped facts render cleanly."""
    pytest.importorskip("vl_convert")
    start = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    end = start + timedelta(days=7)
    window = ReviewWindow(
        kind=WindowKind.PERIOD,
        id="win-rich",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=start,
        end=end,
        previous_id=None,
    )
    data = ReviewData(
        repo="example/project",
        window=window,
        facts=[
            Fact(
                id="git.commits",
                section="changes",
                value=12,
                unit="commits",
                n=12,
                source="git",
                query="git log",
                definition="Total commits.",
                read_at=end,
                status=FactStatus.OK,
            ),
            Fact(
                id="git.net_change",
                section="changes",
                value={"all": {"files": 4, "added": 10}, "note": "ok"},
                unit="lines",
                n=6,
                source="git",
                query="git diff",
                definition="Net change.",
                read_at=end,
                status=FactStatus.OK,
            ),
            Fact(
                id="prometheus.latency_series",
                section="service",
                value=[
                    {"time": "2026-11-01T00:00:00Z", "value": 1.2, "label": "t1"},
                    {"metric": {"row": "stage"}, "value": 0.9, "time": "2026-11-02T00:00:00Z"},
                    {"label": "t3", "time": "2026-11-03T00:00:00Z", "count": 5},
                    {"label": "t4", "time": "2026-11-04T00:00:00Z", "value": 1.0},
                    {"label": "t5", "time": "2026-11-05T00:00:00Z", "value": 1.1},
                ],
                unit="s",
                n=5,
                source="prometheus",
                query="up",
                definition="Latency trend.",
                read_at=end,
                status=FactStatus.OK,
            ),
            Fact(
                id="listing.merged_titles",
                section="activity",
                value=["feat: a", "fix: b"],
                unit="pull requests",
                n=2,
                source="listing",
                query="pulls",
                definition="Merged titles.",
                read_at=end,
                status=FactStatus.OK,
            ),
            Fact(
                id="loki.errors",
                section="service",
                value=None,
                unit="logs",
                n=None,
                source="loki",
                query="errors",
                definition="Error logs.",
                read_at=end,
                status=FactStatus.SKIPPED,
                reason="loki.url is unset",
            ),
        ],
        disagreements=[
            Disagreement(
                id="d1",
                left="a",
                right="b",
                left_value=10.0,
                right_value=5.0,
                difference=0.5,
                tolerance=0.1,
                definition="Agreement check.",
            )
        ],
        collection=Collection(reads={}, seconds=0.1),
    )

    html_text = render_review_page(data)
    doc = _inspect(html_text)

    assert "loki.url is unset" in html_text
    assert 'data-wide="true"' in html_text
    wide_figs = [fig for fig in doc.figures if fig.fact_id == "prometheus.latency_series"]
    assert len(wide_figs) == 1
    assert wide_figs[0].canvases == 1


def _page_charts(html_text: str) -> dict[str, dict[str, Any]]:
    found = re.search(
        r'<script id="review-charts-data" type="application/json">(.*?)</script>',
        html_text,
        re.DOTALL,
    )
    assert found is not None
    return {spec["id"]: spec for spec in json.loads(found[1])}


def _assert_series_colors(charts: dict[str, dict[str, Any]]) -> None:
    """A chart has 3 colored series at most, then a neutral one, and no status color
    (DESIGN.md C7). The renderer gives a color to a series that names none: the text color to a
    single series, and `cat1` to `cat3` and then `neutral` by position to the others."""
    assert charts
    for chart_id, spec in charts.items():
        series = spec["datasets"]
        assert not any("colors" in one for one in series), chart_id
        if len(series) == 1:
            assert "color" not in series[0], chart_id
            continue
        given = ("cat1", "cat2", "cat3", *["neutral"] * len(series))
        keys = [one.get("color", key) for one, key in zip(series, given, strict=False)]
        colored = [key for key in keys if key != "neutral"]
        assert set(colored) <= {"cat1", "cat2", "cat3"}, chart_id
        assert len(keys) == len(set(keys)), chart_id


def test_top_label_chart_uses_distinct_colors_and_report_renders_executive_and_section_summaries() -> (
    None
):
    """No chart reuses a color, exec summary needs highlight bullets, and every section needs a 1-3 sentence summary (#10101)."""
    from devops_cli.roadmap.project_review.data import (
        CiCdReview,
        CiWorkflowStat,
        IncidentImpact,
        IncidentSection,
        QueriedNumber,
        SloRow,
        SreReview,
    )

    start = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    end = start + timedelta(days=7)
    window = ReviewWindow(
        kind=WindowKind.PERIOD,
        id="2026-W50",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=start,
        end=end,
        previous_id="2026-W49",
    )

    def _fact(fid: str, section: str, value: object, unit: str = "count") -> Fact:
        return Fact(
            id=fid,
            section=section,
            value=value,  # type: ignore[arg-type]
            unit=unit,
            n=None,
            source="test",
            query="q",
            definition=f"Definition of {fid}.",
            read_at=end,
            status=FactStatus.OK,
        )

    data = ReviewData(
        repo="example/demo",
        window=window,
        facts=[
            _fact("git.commits", "changes", 120, "commits"),
            _fact("git.commit_types", "changes", {"fix": 50, "feat": 40, "chore": 30}, "commits"),
            _fact(
                "git.net_change",
                "changes",
                {"all": {"files": 42, "added": 3200, "deleted": 1100}},
                "lines",
            ),
            _fact("git.releases", "changes", {"minor": 2, "patch": 5}, "releases"),
            _fact("listing.issues_opened", "activity", 20, "issues"),
            _fact(
                "listing.issues_closed", "activity", {"completed": 28, "not_planned": 2}, "issues"
            ),
            _fact("listing.pulls_merged", "activity", 45, "pull requests"),
            _fact("listing.lead_time_median", "activity", 24.0, "min"),
            _fact(
                "listing.work_by_label",
                "activity",
                [
                    {
                        "label": "type/bug",
                        "family": "type",
                        "issues_opened": 8,
                        "issues_closed": 12,
                        "pulls_merged": 14,
                        "total": 34,
                    },
                    {
                        "label": "scope/roadmap",
                        "family": "scope",
                        "issues_opened": 6,
                        "issues_closed": 10,
                        "pulls_merged": 11,
                        "total": 27,
                    },
                ],
                "items",
            ),
            _fact(
                "openspec.deltas",
                "openspec",
                {"ADDED": 14, "MODIFIED": 6, "REMOVED": 2, "RENAMED": 0},
                "deltas",
            ),
            _fact("openspec.requirements", "openspec", {"base": 100, "head": 112}, "requirements"),
            _fact("prometheus.service_slo1", "service", 0.985, "ratio"),
            _fact("prometheus.stage_sli", "service", 0.96, "ratio"),
            _fact("prometheus.stage_successes", "service", 500.0, "runs"),
            _fact("prometheus.stage_errors", "service", 12.0, "errors"),
            _fact(
                "prometheus.alerts_firing_hours",
                "alerts",
                [{"labels": {"alertname": "KubeJobFailed"}, "value": 42.5}],
                "hours",
            ),
            _fact("prometheus.notifications", "alerts", 18.0, "notifications"),
            _fact("prometheus.notifications_failed", "alerts", 0.0, "notifications"),
            _fact("prometheus.node_oom_kills", "kubernetes", 3.0, "kills"),
            _fact(
                "prometheus.cpu_throttling",
                "kubernetes",
                [{"labels": {"container": "api", "namespace": "devops"}, "value": 0.45}],
                "ratio",
            ),
            _fact("prometheus.pending_pods", "kubernetes", 4.0, "pods"),
            _fact(
                "prometheus.tool_calls",
                "agentic_jobs",
                [
                    {"labels": {"outcome": "ok", "row": "refine"}, "value": 90.0},
                    {"labels": {"outcome": "error", "row": "refine"}, "value": 10.0},
                ],
                "calls",
            ),
            _fact("listing.renovate_opened", "dependencies", 10, "pull requests"),
            _fact("listing.renovate_merged", "dependencies", 9, "pull requests"),
            _fact("prometheus.oldest_pending_update", "dependencies", 86400.0 * 4, "s"),
            _fact("prometheus.gateway_spend", "spend", 12.5, "USD"),
            _fact("prometheus.cli_spend", "spend", 14.25, "USD"),
        ],
        sre=SreReview(
            slos=[
                SloRow(
                    slo="roadmap-service/rounds",
                    service="roadmap-service",
                    name="rounds",
                    sli_definition="Good rounds / total rounds",
                    objective=0.99,
                    events=QueriedNumber(value=1000.0, query="q"),
                    bad_events=QueriedNumber(value=20.0, query="q"),
                    sli=QueriedNumber(value=0.98, query="q"),
                    budget=QueriedNumber(value=10.0, query="q"),
                    budget_used=QueriedNumber(value=2.0, query="q"),
                    budget_left=QueriedNumber(value=-1.0, query="q"),
                    status="breached",
                ),
                SloRow(
                    slo="llm-gateway/availability",
                    service="llm-gateway",
                    name="availability",
                    sli_definition="Good requests / total requests",
                    objective=0.99,
                    events=QueriedNumber(value=1000.0, query="q"),
                    bad_events=QueriedNumber(value=2.0, query="q"),
                    sli=QueriedNumber(value=0.998, query="q"),
                    budget=QueriedNumber(value=10.0, query="q"),
                    budget_used=QueriedNumber(value=0.2, query="q"),
                    budget_left=QueriedNumber(value=0.8, query="q"),
                    status="met",
                ),
            ],
            incident=IncidentSection(
                summary="roadmap-service/rounds used 200.0% of error budget (>= 50%)",
                triggers=["roadmap-service/rounds used 200.0% of error budget (>= 50%)"],
                impact=IncidentImpact(slo="roadmap-service/rounds"),
                root_cause="GitHub API rate limit exhausted during roadmap rounds.",
            ),
        ),
        ci_cd=CiCdReview(
            total_runs=200,
            succeeded=190,
            failed=10,
            cancelled=0,
            success_rate=0.95,
            avg_duration_s=180.0,
            hist_success_rate=0.90,
            hist_avg_duration_s=210.0,
            workflows=[
                CiWorkflowStat(
                    name="CI",
                    runs=200,
                    succeeded=190,
                    failed=10,
                    cancelled=0,
                    success_rate=0.95,
                    avg_duration_s=180.0,
                    hist_success_rate=0.90,
                    hist_avg_duration_s=210.0,
                )
            ],
        ),
        self_improvement=SelfImprovementReview(
            grades=[{"job": "refine", "grade": 86.0}],
            previous_grades=[{"job": "refine", "grade": 78.0}],
            effects=[{"item": 9001, "verdict": "better"}, {"item": 9002, "verdict": "worse"}],
            loop_coverage=0.75,
        ),
        history=ReviewHistory(
            prior_windows=["2026-W49"],
            metric_deltas=[
                MetricHistoryDelta(
                    fact_id="git.commits",
                    section="changes",
                    unit="commits",
                    current=120.0,
                    previous=100.0,
                    hist_avg=100.0,
                )
            ],
        ),
        collection=Collection(reads={"git": 2}, seconds=1.2),
    )

    html_text = render_review_page(data)

    # 1. Each series of a chart has a color of its own, and none is a status color.
    _assert_series_colors(_page_charts(html_text))

    # 2. Executive summary highlight bullets covering outages, direction, performance, and evals.
    assert 'class="exec-highlights' in html_text
    assert "Outages &amp; reliability:" in html_text
    assert "Project direction:" in html_text
    assert "Performance:" in html_text
    assert "Evals &amp; quality:" in html_text
    assert "roadmap-service/rounds" in html_text
    assert "Workflow eval grades: refine 86.0 (+8.0)" in html_text

    # 3. Every visible section (1-4 + measured catalog sections) renders a .section-summary.
    section_summaries = re.findall(r'<p class="section-summary">(.*?)</p>', html_text, re.DOTALL)
    # 4 overview sections + 10 measured catalog sections (changes, activity, openspec, service,
    # alerts, kubernetes, agentic_jobs, self_improvement, dependencies, spend) = 14 summaries.
    assert len(section_summaries) >= 14
    for text in section_summaries:
        clean = text.strip()
        assert len(clean) >= 20, f"Section summary too short: {clean!r}"
        # 1 to 3 sentences (allowing decimal numbers like 95.0%).
        sentences = [s for s in re.split(r"(?<!\d)\.(?:\s+|$)", clean) if s.strip()]
        assert 1 <= len(sentences) <= 3, f"Expected 1-3 sentences, got {len(sentences)}: {clean!r}"

    # 4. No Source table columns remain in the rendered HTML.
    assert "<th>Source</th>" not in html_text


def test_summaries_healthy_and_fallback_branches() -> None:
    """Healthy SLOs, agentic eval fallback, and custom sections produce concise summaries (#10101)."""
    from devops_cli.roadmap.project_review.data import (
        QueriedNumber,
        RepoReadiness,
        SloRow,
        SreReview,
    )
    from devops_cli.roadmap.project_review.summaries import build_section_summary

    start = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    end = start + timedelta(days=7)
    window = ReviewWindow(
        kind=WindowKind.PERIOD,
        id="2026-W50",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=start,
        end=end,
        previous_id=None,
    )

    def _f(fid: str, section: str, value: object, unit: str = "count") -> Fact:
        return Fact(
            id=fid,
            section=section,
            value=value,  # type: ignore[arg-type]
            unit=unit,
            n=None,
            source="test",
            query="q",
            definition=f"Def {fid}.",
            read_at=end,
            status=FactStatus.OK,
        )

    data = ReviewData(
        repo="example/healthy",
        window=window,
        facts=[
            _f("git.commits", "changes", 10, "commits"),
            _f("git.hotspots", "changes", [{"path": "README.md", "commits": 4}], "commits"),
            _f("listing.issues_opened", "activity", 5, "issues"),
            _f("listing.issues_closed", "activity", 3, "issues"),
            _f("listing.pulls_merged", "activity", 6, "pull requests"),
            _f("openspec.unread_changes", "openspec", [], "changes"),
            _f("prometheus.notifications", "alerts", 4.0, "notifications"),
            _f("prometheus.notifications_failed", "alerts", 1.0, "notifications"),
            _f("prometheus.node_oom_kills", "kubernetes", 0.0, "kills"),
            _f(
                "prometheus.tool_calls",
                "agentic_jobs",
                [
                    {"labels": {"outcome": "ok"}, "value": 95.0},
                    {"labels": {"outcome": "error"}, "value": 5.0},
                ],
                "calls",
            ),
            _f(
                "prometheus.tool_limit_hits",
                "agentic_jobs",
                [{"labels": {"cap": "chars"}, "value": 3.0}],
                "hits",
            ),
            _f(
                "prometheus.spend_by_row",
                "agentic_jobs",
                [{"labels": {"row": "refine"}, "value": 4.5}],
                "USD",
            ),
            _f("custom.metric", "custom_section", 7, "items"),
        ],
        sre=SreReview(
            slos=[
                SloRow(
                    slo="api/avail",
                    service="api",
                    name="avail",
                    sli_definition="good/total",
                    objective=0.99,
                    events=QueriedNumber(value=100.0, query="q"),
                    bad_events=QueriedNumber(value=0.0, query="q"),
                    sli=QueriedNumber(value=1.0, query="q"),
                    budget=QueriedNumber(value=1.0, query="q"),
                    budget_used=QueriedNumber(value=0.0, query="q"),
                    budget_left=QueriedNumber(value=1.0, query="q"),
                    status="met",
                )
            ]
        ),
        readiness=[
            RepoReadiness(
                repo="example/healthy",
                facts=[
                    _f("readiness.ci", "readiness", True, "bool"),
                    _f("readiness.docs", "readiness", True, "bool"),
                ],
            )
        ],
        collection=Collection(reads={}, seconds=0.1),
    )

    html_text = render_review_page(data)
    assert "all 1 tracked SLOs met objective" in html_text
    assert "growing the backlog by 2 net issues" in html_text
    assert "Agentic quality telemetry:" in html_text
    assert "95.0%" in html_text
    assert "custom_section" in html_text
    assert "<th>Source</th>" not in html_text
    assert "no measured metrics" in build_section_summary("other", "Other", [], data)
    assert "unavailable" in build_section_summary("self_improvement", "Self", [], data)
    assert "Prometheus" in build_section_summary("spend", "Spend", [], data)
    assert "Prometheus" in build_section_summary("service", "Service", [], data)
    assert "Dependency" in build_section_summary("dependencies", "Deps", [], data)
    assert "Agentic" in build_section_summary("agentic_jobs", "Jobs", [], data)

    from devops_cli.roadmap.project_review.summaries import build_executive_highlights

    at_risk_highlights = build_executive_highlights(
        data,
        {
            "prometheus.working_set_over_limit": _f(
                "prometheus.working_set_over_limit",
                "kubernetes",
                [{"labels": {"c": "a"}, "value": 0.9}],
            ),
            "prometheus.restarting_containers": _f(
                "prometheus.restarting_containers",
                "kubernetes",
                [{"labels": {"c": "a"}, "value": 2}],
            ),
            "listing.issues_opened": _f("listing.issues_opened", "activity", 4),
            "listing.issues_closed": _f("listing.issues_closed", "activity", 4),
        },
        {"has_data": False, "total_runs": 0},
        {
            "slo_rows": [{"slo": "svc/lat", "status": "at risk", "budget_left": "15%"}],
            "incident": None,
        },
        {"firing_rows": [], "total_rules": 5},
        {"release_summary": None, "label_rows": []},
        None,
    )
    assert any("at risk" in h["text"] for h in at_risk_highlights)
    assert any("balanced" in h["text"] for h in at_risk_highlights)
    assert any("memory limit" in h["text"] for h in at_risk_highlights)


def test_section_12_and_readiness_tables_render_as_charts_with_collapsible_tables() -> None:
    """Section 12 subsections and Section 1 readiness render Chart.js graphics above collapsible
    drill-down tables (#10135)."""
    from devops_cli.roadmap.project_review.data import RepoReadiness

    now = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
    window = ReviewWindow(
        id="2026-W50",
        kind="week",
        start=datetime(2026, 12, 7, 0, 0, tzinfo=UTC),
        end=now,
        base_sha="a" * 40,
        head_sha="b" * 40,
        previous_id="2026-W49",
    )
    si = SelfImprovementReview(
        grades=[
            {
                "job": "stage",
                "repo": "example/repo",
                "grade": 90,
                "grade_label": "90",
                "attempts": 50,
                "successes": 48,
                "ratio": 0.96,
                "ci_low": 0.86,
                "ci_high": 0.99,
                "verdict": "90",
                "infra_share": 0.02,
            },
            {
                "job": "refine",
                "repo": "example/repo",
                "grade": 60,
                "grade_label": "60",
                "attempts": 40,
                "successes": 26,
                "ratio": 0.65,
                "ci_low": 0.5,
                "ci_high": 0.78,
                "verdict": "60",
                "infra_share": 0.0,
            },
            {
                "job": "refine_judge",
                "repo": "example/repo",
                "grade": 50,
                "grade_label": "<60",
                "attempts": 30,
                "successes": 15,
                "ratio": 0.5,
                "ci_low": 0.33,
                "ci_high": 0.67,
                "verdict": "<60",
                "infra_share": 0.0,
            },
            {
                "job": "intake",
                "repo": "example/repo",
                "grade": None,
                "grade_label": "too few",
                "attempts": 5,
                "successes": 5,
                "ratio": 1.0,
                "ci_low": 0.57,
                "ci_high": 1.0,
                "verdict": "too few",
                "infra_share": 0.0,
            },
            {
                "job": "idle_job",
                "repo": "example/repo",
                "grade": None,
                "grade_label": "too few",
                "attempts": 0,
                "successes": 0,
                "ratio": None,
                "ci_low": None,
                "ci_high": None,
                "verdict": "too few",
                "infra_share": 0.0,
            },
        ],
        failure_modes=[
            {"job": "refine", "failure_class": "parser", "count": 10},
            {"job": "refine", "failure_class": "none", "count": 4},
            {"job": "stage", "failure_class": "plan_defect", "count": 2},
        ],
        usage_ranked=[
            {"tool": "read_file", "calls": 120, "errors": 6},
            {"tool": "run_command", "calls": 45, "errors": 3},
        ],
        efficiency_rows=[
            {"job": "stage", "tokens_per_success": 4_500_000.0, "seconds_per_success": 900.0},
            {"job": "refine", "tokens_per_success": 800_000.0, "seconds_per_success": 180.0},
            {"job": "docs_audit", "tokens_per_success": None, "seconds_per_success": None},
        ],
        config_changes=[
            {
                "sha": "abc123456789",
                "merged_at": "2026-12-13T10:00:00+00:00",
                "paths": ["docs/adr/0075-ui.md", "src/devops_cli/roadmap/stage.py"],
                "closing_items": [100],
            },
            {
                "sha": "def987654321",
                "merged_at": "2026-12-12T10:00:00+00:00",
                "paths": ["docs/adr/0076-review.md"],
                "closing_items": [],
            },
        ],
        owner_decisions=[
            {
                "kind": "devops-study",
                "ref": "#9819",
                "title": "Triage latency",
                "detail": "Remove redundant wait",
            },
            {
                "kind": "architecture",
                "ref": "#9900",
                "title": "Store layout",
                "detail": "Keep immutable keys",
            },
        ],
        config_limits=[
            {
                "setting": "roadmap.stage.max_items",
                "live": 10,
                "default": 5,
                "factor": 2.0,
                "bound": ">= 1",
            },
            {
                "setting": "roadmap.stage.timeout",
                "live": 300,
                "default": 300,
                "factor": 1.0,
                "bound": "> 0",
            },
            {
                "setting": "roadmap.refine.workers",
                "live": 4,
                "default": 4,
                "factor": 1.0,
                "bound": ">= 1",
            },
        ],
    )
    data = ReviewData(
        repo="example/repo",
        window=window,
        facts=[],
        readiness=[
            RepoReadiness(
                repo="example/repo",
                facts=[
                    Fact(
                        id="OWN-1",
                        section="readiness",
                        value={"state": "met", "scope": "Repo", "level": "Required"},
                        unit="readiness",
                        n=1,
                        source="github",
                        query="q",
                        definition="d",
                        read_at=now,
                        status=FactStatus.OK,
                    ),
                    Fact(
                        id="OWN-2",
                        section="readiness",
                        value={"state": "not met", "scope": "Repo", "level": "Required"},
                        unit="readiness",
                        n=1,
                        source="github",
                        query="q",
                        definition="d",
                        read_at=now,
                        status=FactStatus.OK,
                    ),
                ],
            )
        ],
        self_improvement=si,
        collection=Collection(reads={}, seconds=0.1),
    )

    html_text = render_review_page(data)
    for chart_id in (
        "chart-sre-readiness",
        "chart-si-job-outcomes",
        "chart-si-grade-mix",
        "chart-si-failure-modes",
        "chart-si-tool-friction",
        "chart-si-efficiency-tokens",
        "chart-si-efficiency-seconds",
        "chart-si-config-changes",
        "chart-si-owner-decisions",
        "chart-si-config-limits",
        "chart-si-config-drift",
    ):
        assert f'data-chart-id="{chart_id}"' in html_text, f"Missing chart {chart_id}"
    assert "Table view (3 rows)" in html_text
    assert "Table view (2 rows)" in html_text
    assert "Table view (5 rows)" in html_text
    assert "1 overridden, 2 at default" in html_text
    _assert_series_colors(_page_charts(html_text))


def test_failure_chart_puts_each_class_after_the_third_in_other() -> None:
    """The failure chart draws the 3 largest classes and "Other", and it loses no failure."""
    counts = {"parser": 9, "types": 7, "tests": 5, "conflict": 3, "plan_defect": 2}
    data = _review_data().model_copy(
        update={
            "self_improvement": SelfImprovementReview(
                failure_modes=[
                    {"job": "stage", "failure_class": name, "count": count}
                    for name, count in counts.items()
                ]
            )
        }
    )
    charts = _page_charts(render_review_page(data))
    _assert_series_colors(charts)
    series = charts["chart-si-failure-modes"]["datasets"]
    assert [(one["label"], one["data"]) for one in series] == [
        ("parser", [9]),
        ("types", [7]),
        ("tests", [5]),
        ("Other", [5]),
    ]


def test_a_single_failure_class_names_no_color() -> None:
    """A failure chart with one class leaves the color to the renderer, which gives the text color."""
    modes = [{"job": "stage", "failure_class": "parser", "count": 9}]
    data = _review_data().model_copy(
        update={"self_improvement": SelfImprovementReview(failure_modes=modes)}
    )
    charts = _page_charts(render_review_page(data))
    _assert_series_colors({"failures": charts["chart-si-failure-modes"]})


def test_the_grade_chart_leaves_out_a_job_with_too_few_attempts() -> None:
    """A job with too few attempts has a ratio and an interval but no grade, so it gets no point:
    not for this window and not for the previous one."""
    too_few = {"job": "intake", "ratio": 1.0, "ci_low": 0.57, "ci_high": 1.0, "verdict": "too few"}
    grade = {"job": "stage", "ratio": 0.96, "ci_low": 0.86, "ci_high": 0.99, "verdict": "90"}
    review = SelfImprovementReview(grades=[too_few, grade], previous_grades=[too_few, grade])
    page = render_review_page(_review_data().model_copy(update={"self_improvement": review}))
    (chart,) = (
        one
        for one in _page_charts(page).values()
        if one["title"] == "Workflow grades and previous window"
    )
    assert chart["labels"] == ["stage", "stage (prev)"]
    assert chart["datasets"][0]["data"] == [0.96, 0.96]
    assert chart["intervals"] == [[0.86, 0.99], [0.86, 0.99]]


def _trend(*metrics: tuple[str, dict[str, float]]) -> dict[str, Any]:
    """Draw the trend chart of the weeks W48 to W50 from the readings of each metric."""
    review = _review_data()
    current = review.window.id
    history = ReviewHistory(
        prior_windows=["2026-W48", "2026-W49"],
        metric_deltas=[
            MetricHistoryDelta(
                fact_id=fact_id,
                section="activity",
                unit="count",
                current=2.0,
                series=[
                    MetricTrendPoint(window_id=week or current, value=value)
                    for week, value in readings.items()
                ],
            )
            for fact_id, readings in metrics
        ],
    )
    page = render_review_page(review.model_copy(update={"history": history}))
    return _page_charts(page)["chart-activity-trend"]


def test_the_trend_chart_draws_each_reading_in_its_week() -> None:
    """A week with no reading of a metric is a gap in its line. The next value does not move into
    that week."""
    chart = _trend(
        ("git.commits", {"2026-W48": 10.0, "2026-W49": 20.0, "": 30.0}),
        ("listing.issues_closed", {"2026-W48": 1.0, "": 9.0}),
    )
    assert chart["labels"][:2] == ["2026-W48", "2026-W49"]
    assert [one["data"] for one in chart["datasets"]] == [[10.0, 20.0, 30.0], [1.0, None, 9.0]]


def test_a_trend_chart_with_one_metric_names_no_color() -> None:
    """When only the commits have a reading, the line has the text color of the renderer."""
    _assert_series_colors({"trend": _trend(("git.commits", {"2026-W48": 10.0, "": 30.0}))})


def test_the_trend_lines_have_the_dash_pattern_of_their_entity() -> None:
    """Each colored line has the dash pattern of its index in SERIES_DASHES (DESIGN.md C7). The
    neutral commits line carries no pattern."""
    chart = _trend(
        ("listing.issues_closed", {"2026-W48": 1.0, "": 9.0}),
        ("listing.pulls_merged", {"2026-W48": 2.0, "": 8.0}),
        ("listing.issues_opened", {"2026-W48": 3.0, "": 7.0}),
        ("git.commits", {"2026-W48": 10.0, "": 30.0}),
    )
    assert [one.get("dash") for one in chart["datasets"]] == [
        list(SERIES_DASHES[0]),
        list(SERIES_DASHES[1]),
        list(SERIES_DASHES[2]),
        None,
    ]


def test_a_trend_chart_with_one_metric_has_no_dash() -> None:
    """A single series keeps the solid line of the renderer (DESIGN.md C7)."""
    chart = _trend(("git.commits", {"2026-W48": 10.0, "": 30.0}))
    assert "dash" not in chart["datasets"][0]


def _table_row_cells(html_text: str, first_cell: str) -> list[str]:
    """Return the cell texts of the table row whose first cell is `first_cell`."""
    for row in re.findall(r"<tr>(.*?)</tr>", html_text, flags=re.DOTALL):
        cells = [
            html.unescape(re.sub(r"<[^>]+>", "", cell)).strip()
            for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.DOTALL)
        ]
        if cells and cells[0] == first_cell:
            return cells
    raise AssertionError(f"no table row starts with {first_cell!r}")


def test_an_effect_row_shows_an_issue_reference_and_comma_separated_flags() -> None:
    """The effects table gives `#7001` for the item and `spike, release` for the flags (#12281)."""
    review = SelfImprovementReview(
        effects=[
            {"item": 7001, "verdict": "better", "flags": ["spike", "release"]},
        ]
    )
    page_text = render_review_page(_review_data().model_copy(update={"self_improvement": review}))
    cells = _table_row_cells(page_text, "#7001")
    assert "#7001" in cells
    assert "spike, release" in cells
    assert "7,001" not in page_text
    assert "['spike', 'release']" not in page_text


def test_an_invalid_signal_line_shows_an_issue_reference() -> None:
    """An invalid signal line row shows its issue as `#7001` and not `7,001` (#12281)."""
    review = SelfImprovementReview(
        invalid_signal_lines=[
            {"label": "invalid signal line", "issue": 7001, "line": 3, "raw": "x", "reason": "bad"}
        ]
    )
    page_text = render_review_page(_review_data().model_copy(update={"self_improvement": review}))
    assert "#7001" in _table_row_cells(page_text, "invalid signal line")
    assert "7,001" not in page_text


def test_an_effect_row_with_no_flags_shows_no_list_text() -> None:
    """An empty flags list gives `-` in the Flags cell, not `[]` (#12281)."""
    review = SelfImprovementReview(effects=[{"item": 7002, "verdict": "worse", "flags": []}])
    page_text = render_review_page(_review_data().model_copy(update={"self_improvement": review}))
    cells = _table_row_cells(page_text, "#7002")
    assert "-" in cells
    assert "[]" not in cells


def test_an_entity_keeps_its_color_in_the_trend_and_the_label_charts() -> None:
    """The trend chart of 4 metrics has no more than 3 colored series, and an entity has the same
    color as in the chart of the labels."""
    history = ReviewHistory(
        prior_windows=["2026-W48"],
        metric_deltas=[
            MetricHistoryDelta(
                fact_id=fact_id,
                section="activity",
                unit="count",
                current=2.0,
                series=[
                    MetricTrendPoint(window_id="2026-W48", value=1.0),
                    MetricTrendPoint(window_id="2026-W49", value=2.0),
                ],
            )
            for fact_id in (
                "git.commits",
                "listing.issues_opened",
                "listing.issues_closed",
                "listing.pulls_merged",
            )
        ],
    )
    review = _review_data()
    row = {"label": "type/fix", "family": "type", "issues_closed": 1, "pulls_merged": 1}
    labels = review.facts[0].model_copy(update={"id": "listing.work_by_label", "value": [row]})
    data = review.model_copy(update={"history": history, "facts": [*review.facts, labels]})
    charts = _page_charts(render_review_page(data))
    _assert_series_colors(charts)
    trend, by_label = (
        {one["label"]: one["color"] for one in charts[chart_id]["datasets"]}
        for chart_id in ("chart-activity-trend", "chart-work-by-label")
    )
    assert len(trend) == 4
    assert by_label.items() <= trend.items()


_REPO_ROOT = Path(__file__).resolve().parents[3]
_CHILD_TIMEOUT_SECONDS = 120
_TIED_SUBSYSTEMS = (
    "roadmap.alternatives",
    "roadmap.big",
    "roadmap.finding_issues",
    "roadmap.fix_checks",
    "roadmap.fix_conflict",
    "roadmap.intake",
    "roadmap.other_a",
    "roadmap.other_b",
    "roadmap.other_c",
    "roadmap.other_d",
    "roadmap.refine",
    "roadmap.release",
    "roadmap.review",
    "roadmap.stage",
)


def _config_limit_rows(subsystems: tuple[str, ...]) -> list[dict[str, Any]]:
    """Give each subsystem one checked setting at its default value."""
    return [
        {"setting": f"{prefix}.check", "live": 1, "default": 1, "factor": 1.0}
        for prefix in subsystems
    ]


def _si_config_limit_chart(subsystems: tuple[str, ...]) -> dict[str, Any]:
    """Return chart-si-config-limits that the page builds from the settings of `subsystems`."""
    charts, _note = _si_config_limit_charts(_config_limit_rows(subsystems))
    return next(one for one in charts if one["id"] == "chart-si-config-limits")


def test_subsystems_with_the_same_count_are_in_name_order() -> None:
    """Two subsystems with one setting each appear in ascending name order (#12280)."""
    chart = _si_config_limit_chart(("roadmap.zulu", "roadmap.alpha"))
    assert chart["labels"] == ["roadmap.alpha", "roadmap.zulu"]


def test_the_12_row_cut_of_tied_subsystems_takes_the_first_names() -> None:
    """14 subsystems with one setting each give the first 12 names in ascending order (#12280)."""
    chart = _si_config_limit_chart(_TIED_SUBSYSTEMS)
    assert chart["labels"] == list(_TIED_SUBSYSTEMS[:12])


def _chart_in_child_process(subsystems: tuple[str, ...], seed: str) -> dict[str, Any]:
    """Draw chart-si-config-limits of `subsystems` in a child process with hash seed `seed`."""
    script = (
        "import json\n"
        "from devops_cli.roadmap.project_review.page import _si_config_limit_charts\n"
        f"rows = {_config_limit_rows(subsystems)!r}\n"
        "charts, _note = _si_config_limit_charts(rows)\n"
        "chart = next(one for one in charts if one['id'] == 'chart-si-config-limits')\n"
        "print(json.dumps({'labels': chart['labels'], 'datasets': chart['datasets']}))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-P", "-c", script],
        cwd=_REPO_ROOT,
        env={
            **os.environ,
            "PYTHONPATH": str(_REPO_ROOT / "src"),
            "PYTHONHASHSEED": seed,
        },
        check=True,
        capture_output=True,
        text=True,
        timeout=_CHILD_TIMEOUT_SECONDS,
    )
    result: dict[str, Any] = json.loads(proc.stdout)
    return result


@pytest.mark.live("python")
def test_two_hash_seeds_build_the_same_subsystem_chart() -> None:
    """Two processes with a different PYTHONHASHSEED draw the same tied-subsystem chart (#12280)."""
    first = _chart_in_child_process(_TIED_SUBSYSTEMS, "1")
    second = _chart_in_child_process(_TIED_SUBSYSTEMS, "2")
    assert first == second
    assert first["labels"] == list(_TIED_SUBSYSTEMS[:12])
