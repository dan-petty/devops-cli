"""Generated job result contract, grade trend constants, and nested setting bounds (#5534)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from devops_cli.docs.generator import JOB_SUCCESS_PAGE, DocGenerator
from devops_cli.roadmap import job_grade_report, job_result
from devops_cli.roadmap.job_result import (
    JOB_RESULTS,
    JOB_RESULTS_MARKER,
    RoadmapJob,
    render_job_results_block,
)
from tests.support.paths import REPO_ROOT

if TYPE_CHECKING:
    from pathlib import Path


def test_job_results_table_covers_every_roadmap_job() -> None:
    assert [entry.job for entry in JOB_RESULTS] == list(RoadmapJob)
    rendered = render_job_results_block()
    assert job_result.LINE_PREFIX in rendered
    assert job_result.NAME_CHARSET_PATTERN in rendered
    for job in RoadmapJob:
        assert f"`{job.value}`" in rendered


def test_changed_job_result_constant_updates_block_and_stale_page_fails_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True)
    page = docs_dir / JOB_SUCCESS_PAGE
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(
        f"# Success\n\n<!-- {JOB_RESULTS_MARKER}_START -->\n"
        f"{render_job_results_block()}\n"
        f"<!-- {JOB_RESULTS_MARKER}_END -->\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(job_result, "LINE_PREFIX", "custom result prefix:")
    blocks = DocGenerator(tmp_path).synced_blocks()
    assert "custom result prefix:" in blocks[JOB_SUCCESS_PAGE]

    ok, errors = DocGenerator(tmp_path).check_docs(docs_dir, docs=blocks)
    assert ok is False
    assert any(JOB_SUCCESS_PAGE in err.message for err in errors)


def test_job_grades_block_reflects_public_trend_constants(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True)
    page = docs_dir / JOB_SUCCESS_PAGE
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(
        "# Success\n\n<!-- JOB_GRADES_START -->\nold\n<!-- JOB_GRADES_END -->\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(job_grade_report, "BROKEN_ATTEMPTS", 9)
    blocks = DocGenerator(tmp_path).synced_blocks()
    assert "`9` attempts or more with no success in `6h`" in blocks[JOB_SUCCESS_PAGE]
    assert f"`{job_grade_report.MIN_VERSION_ATTEMPTS}`" in blocks[JOB_SUCCESS_PAGE]
    assert f"`{job_grade_report.TOP_CLASSES}`" in blocks[JOB_SUCCESS_PAGE]


def test_configuration_docs_emit_nested_rows_and_schema_bounds() -> None:
    content = DocGenerator(REPO_ROOT).generate_configuration_docs()
    rows = {
        line.split(" | ")[0].strip(): line
        for line in content.splitlines()
        if line.startswith("| `")
    }
    assert "| `implement.deadline_ceiling_seconds`" in rows
    ceiling_row = rows["| `implement.deadline_ceiling_seconds`"]
    assert "14400" in ceiling_row
    assert "Bounds:" in ceiling_row

    assert "| `stage.plan_defect_limit`" in rows
    defect_row = rows["| `stage.plan_defect_limit`"]
    assert "12" in defect_row
    assert "Bounds:" in defect_row


def test_job_success_page_has_no_hand_table_outside_markers() -> None:
    page = (REPO_ROOT / "docs" / JOB_SUCCESS_PAGE).read_text(encoding="utf-8")
    _, found_res_start, after_res_start = page.partition(f"<!-- {JOB_RESULTS_MARKER}_START -->")
    _, found_res_end, rest_after_res = after_res_start.partition(
        f"<!-- {JOB_RESULTS_MARKER}_END -->"
    )
    assert found_res_start
    assert found_res_end

    outside = page.partition(f"<!-- {JOB_RESULTS_MARKER}_START -->")[0]
    before_grades, found_g_start, after_g_start = rest_after_res.partition(
        "<!-- JOB_GRADES_START -->"
    )
    _, found_g_end, after_grades = after_g_start.partition("<!-- JOB_GRADES_END -->")
    assert found_g_start
    assert found_g_end
    outside += "\n" + before_grades + "\n" + after_grades

    assert "| Job | Where the line comes from |" not in outside
    assert "5 attempts or more with no success in 6 hours" not in outside
