"""Tests for pytest-testmon configuration, deleted selector, and support bootstrap (#7577)."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

from typer.testing import CliRunner

from devops_cli.commands.test_cmd import app as app_cli
from devops_cli.core import test_durations
from tests.support.paths import REPO_ROOT

runner = CliRunner()

_DELETED_SELECTOR = ".".join(("devops_cli", "core", "test_selection"))


def test_testmondata_is_listed_in_gitignore() -> None:
    """`.testmondata` is ignored beside pytest artifacts in `.gitignore` (#7511, #7577)."""
    ignore_lines = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".testmondata" in ignore_lines


def test_test_selection_module_and_selector_tests_are_removed() -> None:
    """The deleted import-graph selector module and its selector test file are removed (#7577)."""
    assert importlib.util.find_spec(_DELETED_SELECTOR) is None
    assert not (REPO_ROOT / "tests" / "core" / "test_test_selection.py").exists()
    assert (REPO_ROOT / "tests" / "core" / "test_testmon_data.py").exists()


def test_no_python_module_under_src_or_tests_imports_test_selection() -> None:
    """No Python file under `src/` or `tests/` imports the deleted selector module (#7577)."""
    importers: list[str] = []
    for root in (REPO_ROOT / "src", REPO_ROOT / "tests"):
        for path in sorted(root.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module == _DELETED_SELECTOR:
                    importers.append(path.relative_to(REPO_ROOT).as_posix())
                elif isinstance(node, ast.Import) and any(
                    alias.name == _DELETED_SELECTOR for alias in node.names
                ):
                    importers.append(path.relative_to(REPO_ROOT).as_posix())
    assert importers == []


def test_test_durations_docstring_names_test_shards() -> None:
    """`devops_cli.core.test_durations.__doc__` names `devops_cli.core.test_shards` (#7577)."""
    doc = test_durations.__doc__ or ""
    assert "devops_cli.core.test_shards" in doc
    assert _DELETED_SELECTOR not in doc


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


def test_test_cmd_imports_directory_modules_from_test_shards() -> None:
    """`src/devops_cli/commands/test_cmd.py` imports `directory_modules` from
    `devops_cli.core.test_shards` and imports nothing from the deleted selector (#7577)."""
    path = REPO_ROOT / "src" / "devops_cli" / "commands" / "test_cmd.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    shard_names: set[str] = set()
    selection_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module == "devops_cli.core.test_shards":
                shard_names.update(alias.name for alias in node.names)
            elif node.module == _DELETED_SELECTOR:
                selection_names.update(alias.name for alias in node.names)
    assert "directory_modules" in shard_names
    assert selection_names == set()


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
