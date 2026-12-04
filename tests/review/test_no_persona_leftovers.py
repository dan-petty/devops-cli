"""Tests ensuring leftover multi-persona review code and text remain removed (#5046)."""

from __future__ import annotations

import inspect
import re
from pathlib import Path
from typing import get_args, get_origin

import pytest
from pydantic.json_schema import SkipJsonSchema
from typer.testing import CliRunner

from devops_cli.ai.review import adjudication, profile
from devops_cli.ai.review.pipeline import ReviewPipelineOrchestrator
from devops_cli.ai.review_schema import Finding, ReviewResult, SavedFinding
from devops_cli.commands import review as review_commands
from devops_cli.main import app
from devops_cli.output import formatters
from devops_cli.output.formatters import panels

cli = CliRunner()


def _has_skip_json_schema(annotation: object) -> bool:
    if annotation is SkipJsonSchema:
        return True
    origin = get_origin(annotation)
    if origin is SkipJsonSchema:
        return True
    return any(_has_skip_json_schema(arg) for arg in get_args(annotation))


def test_review_pipeline_and_helpers_drop_multi_persona_leftovers() -> None:
    """Verify removed multi-persona APIs, helpers, and docstrings stay absent."""
    sig = inspect.signature(ReviewPipelineOrchestrator.generate_consolidated_report)
    assert "personas" not in sig.parameters

    assert not hasattr(panels, "render_review_result")
    assert not hasattr(panels, "render_review_raw")
    assert not hasattr(formatters, "render_review_result")
    assert not hasattr(formatters, "render_review_raw")

    doc = (profile.__doc__ or "").lower()
    assert "persona review" not in doc
    assert "verification" not in doc
    for stage in ("pre-analysis", "payloads", "group analysis", "report"):
        assert stage in doc

    adjudication_source = Path(adjudication.__file__).read_text(encoding="utf-8")
    assert "another persona's report" not in adjudication_source.lower()


def test_review_schemas_do_not_use_skip_json_schema() -> None:
    """Verify Finding and ReviewResult no longer annotate fields with SkipJsonSchema."""
    for model_cls in (Finding, ReviewResult):
        for field_name, field_info in model_cls.model_fields.items():
            assert not _has_skip_json_schema(field_info.annotation), (
                f"{model_cls.__name__}.{field_name} still uses SkipJsonSchema"
            )
            assert not any(
                isinstance(meta, SkipJsonSchema) or meta is SkipJsonSchema
                for meta in field_info.metadata
            ), f"{model_cls.__name__}.{field_name} still carries SkipJsonSchema metadata"


def test_finding_panel_and_table_show_producer_not_persona(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify finding panels and tables render Producer instead of Persona."""
    finding = SavedFinding(
        severity="HIGH",
        title="Unsafe call",
        description="Checks unsafe behavior",
        location="src/app.py:10",
        fix="Use safe call",
        producer="security",
    )
    panel_text = "\n".join(review_commands._build_finding_panel_lines(finding))
    assert "Producer:" in panel_text
    assert "security" in panel_text
    assert "Persona:" not in panel_text

    captured_columns: list[list[object]] = []

    def _capture_table(*_args: object, columns: list[object], **_kwargs: object) -> None:
        captured_columns.append(list(columns))

    payload_cls = type("Payload", (), {"findings": [finding]})
    orig_loader = review_commands._load_findings_payload
    orig_table = review_commands.print_table
    try:
        review_commands._load_findings_payload = lambda **_kw: ("sess", payload_cls())  # type: ignore[assignment]
        review_commands.print_table = _capture_table  # type: ignore[assignment]
        cli.invoke(review_commands.app, ["findings"])
    finally:
        review_commands._load_findings_payload = orig_loader
        review_commands.print_table = orig_table
        capsys.readouterr()

    assert captured_columns
    headers = [col[0] if isinstance(col, tuple) else col for col in captured_columns[0]]
    assert "Producer" in headers
    assert "Persona" not in headers


def test_corpus_generate_suggests_valid_review_path_command_without_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify `review corpus generate` suggests `devops review path` without `--all`."""
    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(tmp_path / ".data"))
    source = tmp_path / "src"
    source.mkdir()
    (source / "site.yaml").write_text(
        "- name: site\n  hosts: web\n  tasks:\n    - uri:\n        url: https://example.com\n        validate_certs: true\n",
        encoding="utf-8",
    )
    corpus_dir = tmp_path / "corpus"

    generated = cli.invoke(
        app,
        ["review", "corpus", "generate", str(source), "--seed", "7", "--out", str(corpus_dir)],
    )
    assert generated.exit_code == 0, generated.output
    assert "--all" not in generated.output

    match = re.search(r"Review it:\s+(devops review path .+?)$", generated.output, re.MULTILINE)
    assert match is not None, generated.output
    suggested_args = match.group(1).strip().split()[1:]
    dry_run = cli.invoke(app, [*suggested_args, "--dry-run"])
    assert dry_run.exit_code == 0, dry_run.output
