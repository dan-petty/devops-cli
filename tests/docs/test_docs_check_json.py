"""Tests for `devops docs check --format json` and text output (#9546)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from devops_cli.commands.docs import app as docs_app
from devops_cli.docs.defects import (
    RULE_CODE_SPAN_PATH,
    RULE_STALE_GENERATED_DOC,
    DocDefect,
)
from devops_cli.docs.generator import DocGenerator


def _make_tree(root: Path, *, stale: bool = False, bad_path: bool = False) -> Path:
    docs_dir = root / "docs"
    (docs_dir / "commands").mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'sample'\n", encoding="utf-8")
    k8s_content = "# stale k8s\n" if stale else "# k8s\n"
    (docs_dir / "commands" / "k8s.md").write_text(k8s_content, encoding="utf-8")
    if bad_path:
        (docs_dir / "GUIDE.md").write_text(
            "See `src/devops_cli/missing_xyz.py`.\n", encoding="utf-8"
        )
    return docs_dir


def test_docs_check_json_reports_stale_page_and_code_span_defect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`devops docs check --format json` writes version 1 and root-relative defects to stdout."""
    docs_dir = _make_tree(tmp_path, stale=True, bad_path=True)
    monkeypatch.chdir(tmp_path)
    sample_docs = {"commands/k8s.md": "# k8s\n"}
    path_defect = DocDefect(
        path="docs/GUIDE.md",
        line=1,
        rule=RULE_CODE_SPAN_PATH,
        message="docs/GUIDE.md:1: code-span path 'src/devops_cli/missing_xyz.py' does not exist in git",
    )

    with (
        patch.object(DocGenerator, "generate_all_docs", return_value=sample_docs),
        patch("devops_cli.docs.source_argv_collector.check_source_argv", return_value=[]),
        patch("devops_cli.docs.markdown_argv_collector.check_documented_argv", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_paths", return_value=[path_defect]),
        patch("devops_cli.docs.schedule_rows.check_schedule_rows", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_env_vars", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_settings", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_flags", return_value=[]),
        patch("devops_cli.docs.stale_issue.added_change_folder_paths", return_value=[]),
        patch("devops_cli.docs.stale_issue.check_stale_issue_cues", return_value=[]),
    ):
        result = CliRunner().invoke(
            docs_app, ["check", "--output-dir", str(docs_dir), "--format", "json"]
        )

    assert result.exit_code == 1
    assert result.stderr == ""
    payload = json.loads(result.stdout)
    assert payload["version"] == 1
    assert len(payload["defects"]) == 2
    by_rule = {item["rule"]: item for item in payload["defects"]}

    stale = by_rule[RULE_STALE_GENERATED_DOC]
    assert stale["path"] == "docs/commands/k8s.md"
    assert stale["line"] is None
    assert "docs/commands/k8s.md" in stale["message"]
    assert str(tmp_path) not in stale["message"]

    span = by_rule[RULE_CODE_SPAN_PATH]
    assert span["path"] == "docs/GUIDE.md"
    assert span["line"] == 1
    assert str(tmp_path) not in span["path"]


def test_docs_check_json_clean_tree_returns_empty_defects_and_exit_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A clean tree writes `{"version": 1, "defects": []}` to stdout and exits 0."""
    docs_dir = _make_tree(tmp_path, stale=False, bad_path=False)
    monkeypatch.chdir(tmp_path)
    sample_docs = {"commands/k8s.md": "# k8s\n"}

    with (
        patch.object(DocGenerator, "generate_all_docs", return_value=sample_docs),
        patch("devops_cli.docs.source_argv_collector.check_source_argv", return_value=[]),
        patch("devops_cli.docs.markdown_argv_collector.check_documented_argv", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_paths", return_value=[]),
        patch("devops_cli.docs.schedule_rows.check_schedule_rows", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_env_vars", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_settings", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_flags", return_value=[]),
        patch("devops_cli.docs.stale_issue.added_change_folder_paths", return_value=[]),
        patch("devops_cli.docs.stale_issue.check_stale_issue_cues", return_value=[]),
    ):
        result = CliRunner().invoke(
            docs_app, ["check", "--output-dir", str(docs_dir), "--format", "json"]
        )

    assert result.exit_code == 0
    assert result.stderr == ""
    assert json.loads(result.stdout) == {"version": 1, "defects": []}


def test_docs_check_default_text_keeps_out_of_date_line_on_stderr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`devops docs check` with no `--format` writes the out-of-date line to stderr and exits 1."""
    docs_dir = _make_tree(tmp_path, stale=True, bad_path=False)
    monkeypatch.chdir(tmp_path)
    sample_docs = {"commands/k8s.md": "# k8s\n"}

    with (
        patch.object(DocGenerator, "generate_all_docs", return_value=sample_docs),
        patch("devops_cli.docs.source_argv_collector.check_source_argv", return_value=[]),
        patch("devops_cli.docs.markdown_argv_collector.check_documented_argv", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_paths", return_value=[]),
        patch("devops_cli.docs.schedule_rows.check_schedule_rows", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_env_vars", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_settings", return_value=[]),
        patch("devops_cli.docs.path_collector.check_documented_flags", return_value=[]),
        patch("devops_cli.docs.stale_issue.added_change_folder_paths", return_value=[]),
        patch("devops_cli.docs.stale_issue.check_stale_issue_cues", return_value=[]),
    ):
        result = CliRunner().invoke(docs_app, ["check", "--output-dir", str(docs_dir)])

    assert result.exit_code == 1
    assert (
        "Out-of-date documentation file: docs/commands/k8s.md differs from generated content."
        in result.stderr
    )
    assert str(tmp_path) not in result.stderr
