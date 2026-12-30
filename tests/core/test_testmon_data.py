"""Tests for pytest-testmon configuration, deleted selector, and support bootstrap (#7577)."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from devops_cli.commands.test_cmd import app as app_cli
from tests.support.paths import REPO_ROOT

runner = CliRunner()


def test_testmondata_is_listed_in_gitignore() -> None:
    """`.testmondata` is ignored beside pytest artifacts in `.gitignore` (#7511, #7577)."""
    ignore_lines = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".testmondata" in ignore_lines


def test_bootstrap_defines_fixture_or_hook_distinguishes_fixture_and_plain_modules(
    tmp_path: Path,
) -> None:
    """`tests.support.bootstrap.defines_fixture_or_hook` distinguishes fixture modules from plain
    helpers (#7577)."""
    from tests.support.bootstrap import defines_fixture_or_hook

    fixture_mod = tmp_path / "fixture_mod.py"
    fixture_mod.write_text(
        "import pytest\n\n@pytest.fixture\ndef sample() -> int:\n    return 1\n",
        encoding="utf-8",
    )
    plain_mod = tmp_path / "plain_mod.py"
    plain_mod.write_text("VALUE = 42\n", encoding="utf-8")

    assert defines_fixture_or_hook(fixture_mod) is True
    assert defines_fixture_or_hook(plain_mod) is False


def test_docs_and_help_describe_testmon_without_import_graph() -> None:
    """`devops test run --help`, `docs/TESTING.md`, and `docs/commands/test.md` name `--testmon`,
    `--testmon-nocollect`, and `--testmon-noselect` and omit import-graph selection (#7577)."""
    result = runner.invoke(app_cli, ["run", "--help"])
    assert result.exit_code == 0, result.output
    texts = {
        "help": result.output,
        "docs/TESTING.md": (REPO_ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8"),
        "docs/commands/test.md": (REPO_ROOT / "docs" / "commands" / "test.md").read_text(
            encoding="utf-8"
        ),
    }
    for name, text in texts.items():
        for token in ("--testmon", "--testmon-nocollect", "--testmon-noselect"):
            assert token in text, f"{name} missing {token!r}"
        assert "select_tests_for_sources" not in text, (
            f"{name} still names select_tests_for_sources"
        )
        assert "import graph" not in text.lower(), f"{name} still describes an import graph"
