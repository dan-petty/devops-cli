"""Tests for `check_schedule_rows` in `src/devops_cli/docs/schedule_rows.py` (#9686)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from devops_cli.docs.generator import DocGenerator
from devops_cli.docs.schedule_rows import check_schedule_rows


def _write_workflow_doc(root: Path, rows: str) -> None:
    doc = root / "docs" / "ROADMAP_WORKFLOW.md"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text(
        "# Roadmap Workflow\n\n"
        "## Pipeline table\n\n"
        "| Job row | Due predicate | Result line job | Intended result | Permission row | Config setting | Issue |\n"
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n"
        f"{rows}\n",
        encoding="utf-8",
    )


def _write_manifest(root: Path, filename: str, kind: str, name: str) -> None:
    path = root / "k8s" / "devops" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"apiVersion: v1\nkind: {kind}\nmetadata:\n  name: {name}\n",
        encoding="utf-8",
    )


def test_built_clock_row_without_manifest_fails(tmp_path: Path) -> None:
    """A Built row with an `HH:MM UTC` time and no manifest name reports a finding with line number."""
    _write_workflow_doc(
        tmp_path,
        "| `brain-weekly` | Schedule at 01:00 UTC Monday | None | None | `brain` | None | Built |",
    )

    findings = check_schedule_rows(tmp_path)

    assert len(findings) == 1
    assert findings[0].message.startswith("docs/ROADMAP_WORKFLOW.md:7:")
    assert "brain-weekly" in findings[0].message


def test_built_cron_row_without_manifest_fails(tmp_path: Path) -> None:
    """A Built row with a cron expression and no manifest name reports a finding."""
    _write_workflow_doc(
        tmp_path,
        "| `resolve` | Schedule `15 */4 * * *` (UTC) | `resolve` | `answered` | `resolve` | `roadmap.resolve.mode` | Built |",
    )

    findings = check_schedule_rows(tmp_path)

    assert len(findings) == 1
    assert findings[0].message.startswith("docs/ROADMAP_WORKFLOW.md:7:")
    assert "resolve" in findings[0].message


def test_missing_named_manifest_fails(tmp_path: Path) -> None:
    """A Built cron row naming a CronWorkflow absent from `k8s/devops/` reports the missing name."""
    _write_workflow_doc(
        tmp_path,
        "| `resolve` | Schedule `15 */4 * * *` (UTC) (`CronWorkflow missing`) | `resolve` | `answered` | `resolve` | `roadmap.resolve.mode` | Built |",
    )

    findings = check_schedule_rows(tmp_path)

    assert len(findings) == 1
    assert "CronWorkflow" in findings[0].message
    assert "missing" in findings[0].message


def test_existing_manifests_pass(tmp_path: Path) -> None:
    """Built schedule rows naming existing CronWorkflow and CronJob manifests pass cleanly."""
    _write_manifest(tmp_path, "cronworkflow-brain-daily.yaml", "CronWorkflow", "brain-daily")
    _write_manifest(tmp_path, "cronjob-sweep.yaml", "CronJob", "roadmap-sweep")
    _write_workflow_doc(
        tmp_path,
        "| `brain-daily` | Schedule at 02:30 UTC daily (`CronWorkflow brain-daily`) | None | None | `brain` | `roadmap.brain.mode` | Built |\n"
        "| `sweep` | Schedule `*/5 * * * *` (`CronJob roadmap-sweep`) | `sweep` | `checked` | `sweep` | Built-in | Built |",
    )

    assert check_schedule_rows(tmp_path) == []


def test_unbuilt_row_ignored(tmp_path: Path) -> None:
    """A schedule row whose Issue cell is a tracking issue number instead of `Built` is ignored."""
    _write_workflow_doc(
        tmp_path,
        "| `brain-weekly` | Schedule `0 1 * * 1` (UTC) | None | None | `brain` | None | #4693 |",
    )

    assert check_schedule_rows(tmp_path) == []


def test_service_interval_ignored(tmp_path: Path) -> None:
    """A Built row driven by a Service interval rather than a clock time or cron expression is ignored."""
    _write_workflow_doc(
        tmp_path,
        "| `metrics` | Schedule from `roadmap.metrics.interval_minutes` (13 minutes by default) | `grade_check` | `checked` | `metrics` | `roadmap.metrics.interval_minutes` | Built |",
    )

    assert check_schedule_rows(tmp_path) == []


def test_missing_pipeline_table_fails(tmp_path: Path) -> None:
    """A `docs/ROADMAP_WORKFLOW.md` lacking a Pipeline table produces one finding."""
    doc = tmp_path / "docs" / "ROADMAP_WORKFLOW.md"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text("# Roadmap Workflow\n\nNo table here.\n", encoding="utf-8")

    findings = check_schedule_rows(tmp_path)

    assert len(findings) == 1
    assert "Pipeline table" in findings[0].message


def test_check_docs_includes_schedule_row_findings(tmp_path: Path, process_fake: Any) -> None:
    """`DocGenerator.check_docs` runs `check_schedule_rows` and reports bad Built schedule rows."""
    _ = process_fake
    _write_workflow_doc(
        tmp_path,
        "| `brain-daily` | Schedule at 02:30 UTC daily | None | None | `brain` | `roadmap.brain.mode` | Built |",
    )
    generator = DocGenerator(root_dir=tmp_path)

    ok, errors = generator.check_docs(
        tmp_path / "docs",
        docs={},
        check_argv=False,
        check_paths=True,
    )

    assert ok is False
    assert any(
        "brain-daily" in err.message and "docs/ROADMAP_WORKFLOW.md:" in err.message
        for err in errors
    )
