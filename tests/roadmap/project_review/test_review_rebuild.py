"""Offline rebuild tests for `devops roadmap review rebuild` (#4720)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from devops_cli.exceptions.roadmap import RoadmapReviewError
from devops_cli.roadmap.project_review.data import (
    Collection,
    Disagreement,
    Fact,
    FactStatus,
    ReviewData,
    ReviewWindow,
    WindowKind,
    write_review,
)
from devops_cli.roadmap.project_review.rebuild import rebuild_review, summary_markdown


def _sample_data() -> ReviewData:
    start = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    end = start + timedelta(days=7)
    return ReviewData(
        repo="example/project",
        window=ReviewWindow(
            kind=WindowKind.PERIOD,
            id="last-7d",
            base_sha="a" * 40,
            head_sha="b" * 40,
            start=start,
            end=end,
            previous_id=None,
        ),
        facts=[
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
        ],
        disagreements=[],
        collection=Collection(reads={"listing": 1}, seconds=0.5),
    )


@pytest.mark.usefixtures("refuse_requests")
def test_rebuild_writes_page_summary_and_charts_with_no_request(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    """`devops roadmap review rebuild` writes `review.html`, `summary.md`, and chart specs offline."""
    pytest.importorskip("vl_convert")
    data_path = write_review(_sample_data(), tmp_path / "review")

    result = cli("roadmap", "review", "rebuild", str(data_path))

    assert result.exit_code == 0, result.output
    html_path = tmp_path / "review" / "review.html"
    summary_path = tmp_path / "review" / "summary.md"
    chart_path = tmp_path / "review" / "charts" / "git.commit_types.vl.json"
    table_spec_path = tmp_path / "review" / "charts" / "listing.issues_closed.vl.json"
    null_n_spec_path = tmp_path / "review" / "charts" / "listing.issues_opened.vl.json"

    assert html_path.is_file()
    assert summary_path.is_file()
    assert chart_path.is_file()
    assert not table_spec_path.exists()
    assert not null_n_spec_path.exists()

    summary_text = summary_path.read_text(encoding="utf-8")
    assert "listing.issues_opened" in summary_text
    assert "git.commit_types" in summary_text

    spec_payload = json.loads(chart_path.read_text(encoding="utf-8"))
    assert "config" not in spec_payload


@pytest.mark.usefixtures("refuse_requests")
def test_rebuild_review_and_summary_markdown_helpers(tmp_path: Path) -> None:
    """`rebuild_review` returns written paths and `summary_markdown` includes every fact."""
    pytest.importorskip("vl_convert")
    data = _sample_data()
    data_path = write_review(data, tmp_path / "out")

    written = rebuild_review(data_path)
    md = summary_markdown(data)

    assert (tmp_path / "out" / "review.html") in written
    assert (tmp_path / "out" / "summary.md") in written
    assert (tmp_path / "out" / "charts" / "git.commit_types.vl.json") in written
    assert "| Fact | Value | Unit | Status | n | Source |" in md
    assert "| :--- | ---: | :--- | :--- | ---: | :--- |" in md


def test_rebuild_summary_disagreements_and_invalid_data_error(tmp_path: Path) -> None:
    """`summary_markdown` formats skipped facts and disagreements, and invalid inputs raise."""
    start = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    end = start + timedelta(days=7)
    data = ReviewData(
        repo="example/project",
        window=_sample_data().window,
        facts=[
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
                reason="loki.url unset",
            )
        ],
        disagreements=[
            Disagreement(
                id="pair1",
                left="a",
                right="b",
                left_value=10.0,
                right_value=5.0,
                difference=0.5,
                tolerance=0.1,
                definition="Compare a and b.",
            )
        ],
        collection=Collection(reads={}, seconds=0.1),
    )

    md = summary_markdown(data)

    assert "loki.url unset" in md
    assert "**Table 2. Disagreements.**" in md
    assert "`pair1`" in md

    bad_path = tmp_path / "missing.json"
    with pytest.raises(RoadmapReviewError, match="Could not load review data"):
        rebuild_review(bad_path)
