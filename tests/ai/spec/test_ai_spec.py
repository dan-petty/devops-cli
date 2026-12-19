"""Unit tests for Architecture Spec verification (devops ai spec)."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from devops_cli.ai.spec.verifier import verify_architecture_spec
from devops_cli.commands.ai import app
from devops_cli.main import app as root_app

pytestmark = pytest.mark.live("git")

runner = CliRunner()


def test_verify_architecture_spec_default() -> None:
    report = verify_architecture_spec()
    assert report.total_rules >= 1
    assert report.passed_rules >= 1
    assert report.failed_rules == 0


def test_verify_architecture_spec_live(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    good_file = src / "good.py"
    good_file.write_text("def valid_func():\n    return 42\n")

    report = verify_architecture_spec(target_dir=tmp_path)
    assert report.failed_rules == 0
    assert report.passed_rules >= 1


def test_verify_architecture_spec_violations(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    bad_file = src / "bad.py"
    deep_code = (
        "import telnetlib\n"
        "from cgi import parse\n"
        "def deep_nesting():\n"
        "    if 1:\n"
        "        if 2:\n"
        "            if 3:\n"
        "                if 4:\n"
        "                    if 5:\n"
        "                        if 6:\n"
        "                            return True\n"
    )
    bad_file.write_text(deep_code)

    report = verify_architecture_spec(target_dir=tmp_path)
    assert report.failed_rules >= 1
    assert any(r.rule_type == "forbidden_import" and not r.passed for r in report.rule_results)


_SIX_NESTED_IFS = """
def deep():
    if 1:
        if 2:
            if 3:
                if 4:
                    if 5:
                        if 6:
                            return 1
"""


def test_the_spec_verifier_leaves_nesting_depth_to_ruff(tmp_path: Path) -> None:
    """Ruff's PLR1702 caps nesting (#1876), so a deep function with no forbidden import passes,
    with one passing import rule for its file and no indentation rule."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "mod.py").write_text(_SIX_NESTED_IFS, encoding="utf-8")

    report = verify_architecture_spec(target_dir=tmp_path)

    assert [(rule.rule_type, rule.passed, rule.target_path) for rule in report.rule_results] == [
        ("forbidden_import", True, "src/mod.py")
    ]


def test_cli_ai_spec_dry_run() -> None:
    result = runner.invoke(root_app, ["--dry-run", "ai", "spec"])
    assert result.exit_code == 0
    assert "Architecture specification verified" in result.stdout


def test_cli_ai_spec_live(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "test.py").write_text("def fn(): return 1\n")
    result = runner.invoke(app, ["spec", "--target", str(tmp_path)])
    assert result.exit_code == 0
    assert "Architecture specification verified" in result.stdout
