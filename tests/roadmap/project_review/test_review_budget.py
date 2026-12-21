"""Budget, dry-run, offline rebuild, `dot_interval`, N.8/N.9, and 40d-expiry tests (#5219)."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest
from typer.testing import CliRunner

from devops_cli.config.settings import load_settings
from devops_cli.main import app
from devops_cli.models.prometheus import PrometheusQueryResult, PrometheusSeries
from devops_cli.roadmap.project_review.closing_commit import ClosingCommitRecord
from devops_cli.roadmap.project_review.data import (
    DATA_FILENAME,
    Fact,
    FactStatus,
    ProjectNamespaces,
    ReviewData,
    ReviewWindow,
    SelfImprovementReview,
    WindowKind,
)
from devops_cli.roadmap.project_review.effect_rows import UsageErrorRecord
from devops_cli.roadmap.project_review.figures import figure_spec, spec_problems
from devops_cli.roadmap.project_review.narrative import _known_issue_numbers
from devops_cli.roadmap.project_review.page import page_figures, render_review_page
from devops_cli.roadmap.project_review.readers import Reads
from devops_cli.roadmap.project_review.rebuild import rebuild_review
from devops_cli.roadmap.project_review.self_improvement import (
    collect_config_limits,
    evaluate_self_improvement,
)
from devops_cli.roadmap.project_review.window import Tag
from devops_cli.roadmap.stores.listing_snapshot import (
    LISTING_SCHEMA_KEY,
    FileSnapshotStore,
    ListingSnapshot,
    review_listing,
    snapshot_root,
)
from devops_cli.roadmap.stores.store import IssueRecord
from devops_cli.roadmap.version_compare import VersionAttempt

pytestmark = pytest.mark.live("git")

T0 = datetime(2026, 11, 23, 0, 0, tzinfo=UTC)
T1 = datetime(2026, 11, 30, 0, 0, tzinfo=UTC)


class _RebuildInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.section_ids: list[str] = []
        self.details_count: int = 0
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if tag == "section" and attr_map.get("id"):
            self.section_ids.append(str(attr_map["id"]))
        elif tag == "details":
            self.details_count += 1
        elif tag == "a" and attr_map.get("href"):
            self.links.append(str(attr_map["href"]))


def test_dry_run_lists_self_improvement_queries_without_issue_search(
    tmp_path: Path,
) -> None:
    """`devops roadmap review run --last 7d --dry-run` lists grades, result lines, usage, config, probes."""
    runner = CliRunner()
    result = runner.invoke(app, ["roadmap", "review", "run", "--last", "7d", "--dry-run"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert "self_improvement.grades" in out
    assert "self_improvement.result_lines" in out
    assert "self_improvement.usage_errors" in out
    assert "self_improvement.usage_group_commands" in out
    assert "self_improvement.config_changes" in out
    assert "self_improvement.retention_probe_prom" in out
    assert "self_improvement.retention_probe_loki" in out
    assert "search/issues" not in out


def test_budget_with_20_signal_lines_stays_under_60_queries_and_zero_github(
    tmp_path: Path,
) -> None:
    """20 signal lines across linked items execute 0 extra GitHub requests and <= 60 telemetry queries."""
    subprocess.run(
        ["git", "-C", str(tmp_path), "init", "-b", "main"],
        check=True,
        capture_output=True,
    )
    issues = [
        IssueRecord(
            number=6000 + idx,
            title="fix(roadmap): sample improvement",
            url=f"https://example.com/issues/{6000 + idx}",
            body=(
                f'<!-- devops-signal {{"kind":"job_grade","job":"{"intake" if idx % 2 == 0 else "refine"}"}} -->'
            ),
            state="closed",
            labels=["type/fix"],
            created_at=T0 - timedelta(days=5),
            closed_at=T0 + timedelta(days=1),
            updated_at=T0 + timedelta(days=1),
        )
        for idx in range(20)
    ]
    snapshot = ListingSnapshot(
        schema_key=LISTING_SCHEMA_KEY,
        repo="dan-petty/devops-cli",
        full_at=T0 - timedelta(days=10),
        watermark=T1,
        issues=issues,
    )
    settings = load_settings().model_copy(
        update={
            "loki": load_settings().loki.model_copy(update={"url": "https://loki.example.com"}),
            "prometheus": load_settings().prometheus.model_copy(
                update={"url": "https://prom.example.com"}
            ),
        }
    )
    window = ReviewWindow(
        kind=WindowKind.WEEK,
        id="2026-W48",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=T0,
        end=T1,
        previous_id="2026-W47",
    )
    reads = Reads()
    loki_calls: list[int] = []
    prom_calls: list[int] = []

    def fake_loki(queries: list[str], _url: str, _at: str) -> list[PrometheusQueryResult]:
        loki_calls.append(len(queries))
        return [
            PrometheusQueryResult(
                status="success",
                series=[
                    PrometheusSeries(
                        metric={
                            "roadmap_job": "intake",
                            "repo": "dan-petty/devops-cli",
                            "success": "true",
                            "infra": "false",
                        },
                        value="40",
                    )
                ],
            )
            for _ in queries
        ]

    def fake_prom(_url: str, _level: object, _expr: str, _at: datetime) -> PrometheusQueryResult:
        prom_calls.append(1)
        return PrometheusQueryResult(
            status="success",
            series=[PrometheusSeries(metric={}, value=str(int(T0.timestamp() - 86400 * 20)))],
        )

    review = evaluate_self_improvement(
        tmp_path,
        "dan-petty/devops-cli",
        window,
        settings,
        snapshot=snapshot,
        reads=reads,
        loki_metrics_fn=fake_loki,
        prometheus_fn=fake_prom,
        result_lines_fn=lambda *_args, **_kwargs: [],
        usage_records_fn=lambda *_args, **_kwargs: [],
        now=T1,
    )
    total_queries = sum(loki_calls) + sum(prom_calls)
    assert reads.counts.get("github", 0) == 0
    assert reads.counts.get("listing", 0) == 0
    assert 0 < total_queries <= 60
    assert sum(int(item["count"]) for item in review.signal_links) == 20


def test_expired_40d_window_shows_expired_never_zero_and_reuses_stored_compares() -> None:
    """A 40-day-old window avoids 0s, reports `expired`, and reuses stored compares from `previous_data`."""
    now = datetime(2026, 12, 8, 0, 0, tzinfo=UTC)
    old_end = now - timedelta(days=40)
    old_start = old_end - timedelta(days=7)
    window = ReviewWindow(
        kind=WindowKind.WEEK,
        id="2026-W43",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=old_start,
        end=old_end,
        previous_id="2026-W42",
    )
    stored = ReviewData(
        repo="dan-petty/devops-cli",
        window=window.model_copy(update={"id": "2026-W42"}),
        facts=[],
        self_improvement=SelfImprovementReview(
            effects=[
                {
                    "item": 4848,
                    "kind": "usage_error",
                    "series_key": "usage_error:gh",
                    "role": "fix",
                    "label": "gh issue view --json",
                    "p_value": 0.002,
                    "q_value": 0.004,
                    "verdict": "fell",
                    "stored": False,
                }
            ]
        ),
    )
    snapshot = ListingSnapshot(
        schema_key=LISTING_SCHEMA_KEY,
        repo="dan-petty/devops-cli",
        full_at=old_start,
        watermark=old_end,
        issues=[
            IssueRecord(
                number=4848,
                title="fix(cli): cached",
                url="https://example.com/issues/4848",
                body='<!-- devops-signal {"kind":"usage_error","path":"gh issue view","name":"--json"} -->',
                state="closed",
                created_at=old_start,
                closed_at=old_end,
                updated_at=old_end,
            )
        ],
    )
    res = evaluate_self_improvement(
        Path("."),
        "dan-petty/devops-cli",
        window,
        load_settings(),
        snapshot=snapshot,
        previous_data=stored,
        now=now,
    )
    assert res.expired is True
    assert res.effects[0]["verdict"] == "fell"
    assert res.effects[0]["stored"] is True


def test_rebuild_renders_section_order_details_no_dots_n8_and_n9(
    tmp_path: Path,
) -> None:
    """Offline `rebuild_review` places `self_improvement` between `agentic_jobs` and `dependencies`,
    renders `<details>` tables, omits dots for `too few`/`pending`/`removed`/`check the measure`,
    shows N.8 (`check the measure`, `worse`, `devops-study`), and renders N.9 limits & coverage."""
    window = ReviewWindow(
        kind=WindowKind.WEEK,
        id="2026-W48",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=T0,
        end=T1,
        previous_id="2026-W47",
    )
    settings = load_settings()
    limits = collect_config_limits(settings)[:2]
    data = ReviewData(
        repo="dan-petty/devops-cli",
        window=window,
        facts=[
            Fact(
                id="prometheus.spend_by_row",
                section="agentic_jobs",
                value=12.5,
                unit="USD",
                n=1,
                source="prometheus",
                query="sum(spend)",
                definition="Spend by row.",
                read_at=T1,
                status=FactStatus.OK,
            ),
            Fact(
                id="prometheus.runner_jobs_slo2",
                section="service",
                value=0.0,
                unit="jobs",
                n=1,
                source="prometheus",
                query="slo2",
                definition="Runner jobs over SLO 2.",
                read_at=T1,
                status=FactStatus.OK,
            ),
            Fact(
                id="listing.renovate_opened",
                section="dependencies",
                value=3,
                unit="pull requests",
                n=1,
                source="listing",
                query="repos/{repo}/issues",
                definition="Renovate PRs opened.",
                read_at=T1,
                status=FactStatus.OK,
            ),
        ],
        self_improvement=SelfImprovementReview(
            grades=[
                {
                    "job": "intake",
                    "ratio": 0.90,
                    "ci_low": 0.85,
                    "ci_high": 0.95,
                    "verdict": "90",
                }
            ],
            previous_grades=[
                {
                    "job": "intake",
                    "ratio": 0.85,
                    "ci_low": 0.80,
                    "ci_high": 0.90,
                    "verdict": "80",
                }
            ],
            effects=[
                {
                    "item": 4848,
                    "kind": "usage_error",
                    "series_key": "usage_error:gh",
                    "label": "gh issue view --json",
                    "before_value": 10.0,
                    "after_value": 0.0,
                    "verdict": "removed",
                },
                {
                    "item": 4849,
                    "kind": "job_grade",
                    "series_key": "job_grade:stage",
                    "label": "stage (success)",
                    "verdict": "too few",
                },
                {
                    "item": 4850,
                    "kind": "job_grade",
                    "series_key": "job_grade:implement",
                    "label": "implement (success)",
                    "verdict": "pending until 2026-12-10",
                },
                {
                    "item": 4851,
                    "kind": "job_grade",
                    "series_key": "job_grade:prepare",
                    "label": "prepare (success)",
                    "before_value": 0.80,
                    "after_value": 1.00,
                    "verdict": "check the measure",
                },
                {
                    "item": 4852,
                    "kind": "job_grade",
                    "series_key": "job_grade:refine",
                    "label": "refine (success)",
                    "before_value": 0.90,
                    "after_value": 0.70,
                    "ci95_half_width": 0.05,
                    "verdict": "worse",
                },
            ],
            usage_rate_series=[
                {
                    "time": "2026-11-24T00:00:00Z",
                    "label": "usage_errors_per_1k",
                    "value": 5.0,
                    "entity": "prometheus",
                }
            ],
            owner_decisions=[
                {
                    "kind": "check the measure",
                    "ref": "#4851",
                    "title": "prepare",
                    "detail": "verdict=check the measure",
                },
                {
                    "kind": "worse",
                    "ref": "#4852",
                    "title": "refine",
                    "detail": "verdict=worse",
                },
                {
                    "kind": "devops-study",
                    "ref": "#5222",
                    "title": "signal links",
                    "detail": "2026-11-20: adopted",
                },
            ],
            config_limits=limits,
            coverage_rows=[
                {
                    "job": "intake",
                    "oldest_line": "2026-11-12T12:58:03Z",
                    "covered_hours": 168.0,
                    "expected_hours": 168.0,
                    "partial": False,
                }
            ],
        ),
    )

    figs = page_figures(data)
    eff_fig = next(f for f in figs if f.fact_id == "loop.effects")
    eff_spec = figure_spec(eff_fig)
    assert eff_spec is not None
    assert spec_problems(eff_spec) == []
    plotted_labels = [row["label"] for row in eff_spec["data"]["values"]]
    assert plotted_labels == ["#4852 refine (success)"]

    data_path = tmp_path / DATA_FILENAME
    data_path.write_text(data.model_dump_json(indent=2), encoding="utf-8")
    written = rebuild_review(data_path)
    html_text = (tmp_path / "review.html").read_text(encoding="utf-8")
    assert written
    inspector = _RebuildInspector()
    inspector.feed(html_text)
    assert inspector.section_ids.index("agentic_jobs") < inspector.section_ids.index(
        "self_improvement"
    )
    assert inspector.section_ids.index("self_improvement") < inspector.section_ids.index(
        "dependencies"
    )
    assert inspector.details_count >= len(figs)
    assert "#fact-prometheus-runner_jobs_slo2" in inspector.links
    assert "devops-study" in html_text
    assert "check the measure" in html_text
    assert "worse" in html_text
    assert "2026-11-12T12:58:03Z" in html_text
    # Ensure `render_review_page` matches offline cleanly
    assert "Workflow grades and improvements" in render_review_page(data)
    assert (
        json.loads((tmp_path / "charts" / "loop.effects.vl.json").read_text(encoding="utf-8"))[
            "data"
        ]["values"][0]["verdict"]
        == "worse"
    )
    known_nums = _known_issue_numbers(data)
    assert 4852 in known_nums
    assert 5222 in known_nums

    # Expired section & no-dots chart fallback also render cleanly
    expired_data = data.model_copy(
        update={
            "self_improvement": SelfImprovementReview(
                expired=True,
                expired_reason="retention 30d exceeded",
                effects=[
                    {
                        "item": 4849,
                        "kind": "job_grade",
                        "series_key": "job_grade:stage",
                        "label": "stage (success)",
                        "verdict": "too few",
                    }
                ],
                tier_candidates=[{"job": "stage", "model": "sonnet", "reason": "held"}],
            )
        }
    )
    expired_html = render_review_page(expired_data)
    assert "Window expired" in expired_html
    assert "Model tier candidates" in expired_html


@pytest.mark.parametrize("kept_by", ["review", "intake"])
def test_self_improvement_mixed_links_owner_decisions_and_live_limits(
    tmp_path: Path,
    config: object,
    kept_by: str,
) -> None:
    """Exercise efficiency, usage_error, tool_error, config links, open PRs, and live config overrides."""
    subprocess.run(
        ["git", "-C", str(tmp_path), "init", "-b", "main"],
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Test"], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.email", "t@example.com"],
        check=True,
    )
    (tmp_path / "k8s.txt").write_text("cfg\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "k8s.txt"], check=True)
    env1 = {
        **os.environ,
        "GIT_AUTHOR_DATE": "2026-11-24T00:00:00Z",
        "GIT_COMMITTER_DATE": "2026-11-24T00:00:00Z",
    }
    subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-m", "fix(cli): hint\n\nCloses #7001"],
        check=True,
        capture_output=True,
        env=env1,
    )
    subprocess.run(["git", "-C", str(tmp_path), "tag", "v0.300.0"], check=True, env=env1)
    subprocess.run(["git", "-C", str(tmp_path), "tag", "v1.0.0"], check=True, env=env1)
    (tmp_path / "k8s2.txt").write_text("cfg2\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "k8s2.txt"], check=True)
    env2 = {
        **os.environ,
        "GIT_AUTHOR_DATE": "2026-11-28T00:00:00Z",
        "GIT_COMMITTER_DATE": "2026-11-28T00:00:00Z",
    }
    subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-m", "feat(cli): release v1.1.1"],
        check=True,
        capture_output=True,
        env=env2,
    )
    subprocess.run(["git", "-C", str(tmp_path), "tag", "v1.1.1"], check=True, env=env2)

    snapshot = ListingSnapshot(
        schema_key=LISTING_SCHEMA_KEY,
        repo="dan-petty/devops-cli",
        full_at=T0 - timedelta(days=10),
        watermark=T1,
        issues=[
            IssueRecord(
                number=7001,
                title="fix(cli): all signal kinds",
                url="https://example.com/issues/7001",
                body="\n\n".join(
                    [
                        '<!-- devops-signal {"kind":"job_efficiency","job":"refine","measure":"tokens"} -->',
                        '<!-- devops-signal {"kind":"usage_error","path":"gh issue view","name":"--json"} -->',
                        '<!-- devops-signal {"kind":"usage_error","path":"gh pr view"} -->',
                        '<!-- devops-signal {"kind":"tool_error","row":"implement","tool":"rg"} -->',
                        '<!-- devops-signal {"kind":"config","setting":"roadmap.intake.limit","fact":"loop.coverage","expect":"up"} -->',
                    ]
                ),
                state="closed",
                labels=["type/fix"],
                created_at=T0 - timedelta(days=3),
                closed_at=T0 + timedelta(days=1),
                updated_at=T0 + timedelta(days=1),
            ),
            IssueRecord(
                number=7002,
                title="feat(roadmap): needs decision",
                url="https://example.com/issues/7002",
                body='<!-- devops-study: {"v":1,"date":"2026-11-25","topic":"bounds","decision":"keep 10"} -->',
                state="open",
                labels=["owner/human"],
                created_at=T0,
                updated_at=T0,
            ),
            IssueRecord(
                number=7003,
                title="fix(cli): open PR closing 7001",
                url="https://example.com/pull/7003",
                body="Closes #7001",
                state="open",
                pull_request=True,
                created_at=T0,
                updated_at=T0,
            ),
        ],
    )
    commits = [
        ClosingCommitRecord(
            sha="a" * 40,
            merged_at=T0 + timedelta(days=1),
            message="chore: update values",
            paths=("docs/adr/0062-test.md",),
        )
    ]
    window = ReviewWindow(
        kind=WindowKind.WEEK,
        id="2026-W48",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=T0,
        end=T1,
        previous_id="2026-W47",
    )
    settings = load_settings().model_copy(
        update={
            "loki": load_settings().loki.model_copy(update={"url": "https://loki.example.com"}),
            "prometheus": load_settings().prometheus.model_copy(
                update={"url": "https://prom.example.com"}
            ),
        }
    )

    def fake_attempts(
        _url: str, _s: datetime, _e: datetime, _r: object, _j: str | None
    ) -> list[VersionAttempt]:
        return [
            VersionAttempt(
                job="refine",
                repo="dan-petty/devops-cli",
                version="0.300.0",
                at=T0 + timedelta(hours=12),
                success=True,
                tokens=200,
            )
        ]

    def fake_usage(_url: str, _s: datetime, _e: datetime) -> list[UsageErrorRecord]:
        return [
            UsageErrorRecord(
                at=T0 + timedelta(hours=6),
                group="gh",
                path="gh issue view",
                name="--json",
                version="0.300.0",
            )
        ]

    res = evaluate_self_improvement(
        tmp_path,
        "dan-petty/devops-cli",
        window,
        settings,
        snapshot=snapshot,
        commits=commits,
        tags=[Tag(name="v0.300.0", created=T0 + timedelta(days=1))],
        loki_metrics_fn=lambda qs, _u, _a: [
            PrometheusQueryResult(status="success", series=[]) for _ in qs
        ],
        prometheus_fn=lambda _u, _l, _e, _a: PrometheusQueryResult(
            status="success", series=[PrometheusSeries(metric={}, value="2")]
        ),
        result_lines_fn=fake_attempts,
        usage_records_fn=fake_usage,
        live_config={"roadmap.intake.limit": 20},
        now=T1,
        namespaces=ProjectNamespaces(names=("devops",)),
    )
    assert len(res.effects) == 5
    assert any(d["kind"] == "open_pr" for d in res.owner_decisions)
    assert any(d["kind"] == "owner/human" for d in res.owner_decisions)
    assert any(d["kind"] == "devops-study" for d in res.owner_decisions)
    assert any(c.get("changes") == 2 for c in res.config_changes)
    limits = collect_config_limits(settings, live_config={"roadmap.intake.limit": 20})
    assert limits

    # `run_review` grades the jobs from the snapshot that the dispatch of a review keeps.
    import yaml

    from devops_cli.roadmap.project_review.catalog import load_catalog
    from devops_cli.roadmap.project_review.review import run_review
    from devops_cli.roadmap.project_review.window import parse_window

    assert callable(config)
    config(data={"dir": str(tmp_path / "data")})
    cat_path = tmp_path / "catalog.yaml"
    cat_path.write_text(
        yaml.safe_dump(
            {
                "version": 1,
                "sections": [
                    {
                        "id": "self_improvement",
                        "title": "Workflow grades and improvements",
                    }
                ],
                "readers": {},
                "facts": [],
                "disagreements": [],
            }
        ),
        encoding="utf-8",
    )
    # The snapshot goes where the dispatch of a review or intake keeps it (#9976). The review
    # reads its own snapshot, else the snapshot of intake.
    store = review_listing() if kept_by == "review" else FileSnapshotStore(snapshot_root())
    store.save(snapshot)
    assert store.load("dan-petty/devops-cli") is not None
    reviewed = run_review(
        tmp_path,
        "dan-petty/devops-cli",
        parse_window(version="v1.0.0..v1.1.1", now=T1),
        catalog=load_catalog(cat_path),
        now=T1,
    )
    assert reviewed.self_improvement is not None
    assert len(reviewed.self_improvement.effects) == 5


def test_owner_decisions_exclude_closed_devops_study_items(tmp_path: Path) -> None:
    """`owner_decisions` includes `devops-study` rows only for open non-PR issues (#10124)."""
    snapshot = ListingSnapshot(
        schema_key=LISTING_SCHEMA_KEY,
        repo="dan-petty/devops-cli",
        full_at=T0 - timedelta(days=10),
        watermark=T1,
        issues=[
            IssueRecord(
                number=7101,
                title="feat(roadmap): active study item",
                url="https://example.com/issues/7101",
                body=(
                    '<!-- devops-study: {"v":1,"date":"2026-11-26",'
                    '"topic":"open study","decision":"keep open option"} -->'
                ),
                state="open",
                created_at=T0,
                updated_at=T0,
            ),
            IssueRecord(
                number=7102,
                title="fix(roadmap): delivered study item",
                url="https://example.com/issues/7102",
                body=(
                    '<!-- devops-study: {"v":1,"date":"2026-11-25",'
                    '"topic":"closed study","decision":"already merged"} -->'
                ),
                state="closed",
                created_at=T0 - timedelta(days=2),
                closed_at=T0 + timedelta(days=1),
                updated_at=T0 + timedelta(days=1),
            ),
            IssueRecord(
                number=7103,
                title="fix(roadmap): pull request with study marker",
                url="https://example.com/pull/7103",
                body=(
                    '<!-- devops-study: {"v":1,"date":"2026-11-26",'
                    '"topic":"pr study","decision":"ignore pull request"} -->'
                ),
                state="open",
                pull_request=True,
                created_at=T0,
                updated_at=T0,
            ),
        ],
    )
    window = ReviewWindow(
        kind=WindowKind.WEEK,
        id="2026-W48",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=T0,
        end=T1,
        previous_id="2026-W47",
    )
    settings = load_settings()

    res = evaluate_self_improvement(
        tmp_path,
        "dan-petty/devops-cli",
        window,
        settings,
        snapshot=snapshot,
        commits=[],
        tags=[],
        loki_metrics_fn=lambda qs, _u, _a: [
            PrometheusQueryResult(status="success", series=[]) for _ in qs
        ],
        prometheus_fn=lambda _u, _l, _e, _a: PrometheusQueryResult(status="success", series=[]),
        result_lines_fn=lambda _u, _s, _e, _r, _j: [],
        usage_records_fn=lambda _u, _s, _e: [],
        live_config={},
        now=T1,
    )

    assert res.owner_decisions == [
        {
            "kind": "devops-study",
            "ref": "#7101",
            "title": "open study",
            "detail": "2026-11-26: keep open option",
        }
    ]
