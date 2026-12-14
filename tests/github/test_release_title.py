"""A hidden release type cannot ship runtime code (#5224)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.github.release_title import hidden_type_problem, hidden_types, releasable_types

CONFIG = {
    "changelog-sections": [
        {"type": "feat", "section": "Features"},
        {"type": "fix", "section": "Bug Fixes"},
        {"type": "refactor", "section": "Code Refactoring"},
        {"type": "docs", "section": "Documentation", "hidden": True},
        {"type": "chore", "section": "Chores", "hidden": True},
    ]
}


def test_the_hidden_types_come_from_the_config() -> None:
    assert hidden_types(CONFIG) == {"docs", "chore"}


def test_a_docs_title_with_code_is_refused_naming_the_types_and_the_path() -> None:
    problem = hidden_type_problem(
        "docs(cli): remove the sync", ["src/devops_cli/commands/docs.py"], CONFIG
    )

    assert problem is not None
    assert (
        "docs" in problem,
        "`feat`" in problem,
        "src/devops_cli/commands/docs.py" in problem,
    ) == (
        True,
        True,
        True,
    )


def test_a_docs_title_with_documents_only_passes() -> None:
    paths = ["docs/CLI_REFERENCE.md", "src/devops_cli/ai/knowledge_base/tools/helm.md"]

    assert hidden_type_problem("docs(cli): a page", paths, CONFIG) is None


def test_a_shown_type_with_code_passes() -> None:
    assert (
        hidden_type_problem("refactor(cli): remove it", ["src/devops_cli/commands/docs.py"], CONFIG)
        is None
    )


def test_a_type_that_the_config_does_not_list_ships_no_runtime_code() -> None:
    """commitizen accepts `bump`, and release-please releases no type that the config does not
    list (#8045)."""
    problem = hidden_type_problem(
        "bump(cli): raise it", ["src/devops_cli/commands/docs.py"], CONFIG
    )

    assert problem is not None
    assert "`bump` ships no release" in problem


def test_a_changed_config_changes_the_verdict() -> None:
    config = {
        "changelog-sections": [
            {"type": "feat", "section": "Features", "hidden": True},
        ]
    }

    assert hidden_types(config) == {"feat"}
    assert (
        hidden_type_problem("feat(cli): a change", ["src/devops_cli/commands/docs.py"], config)
        is not None
    )


def test_a_config_without_sections_holds_no_types() -> None:
    assert (hidden_types({}), releasable_types({})) == (set(), [])


def test_runtime_code_keeps_the_source_files_and_no_document() -> None:
    from devops_cli.github.release_title import runtime_code

    assert runtime_code(
        [
            "src/devops_cli/commands/docs.py",
            "src/devops_cli/ai/knowledge_base/tools/helm.md",
            "docs/CLI_REFERENCE.md",
        ]
    ) == ["src/devops_cli/commands/docs.py"]


def test_the_main_function_refuses_and_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import json

    from devops_cli.github.release_title import main

    config_path = tmp_path / "release-please-config.json"
    config_path.write_text(json.dumps(CONFIG), encoding="utf-8")
    files = tmp_path / "files.txt"
    files.write_text("src/devops_cli/commands/docs.py\n", encoding="utf-8")

    refused = main(
        ["--title", "docs(cli): a change", "--files", str(files), "--config", str(config_path)]
    )
    passed = main(
        ["--title", "refactor(cli): a change", "--files", str(files), "--config", str(config_path)]
    )

    assert (refused, passed) == (1, 0)
    out = capsys.readouterr().out
    assert "::error:" in out
    assert "ships a release" in out


def _run_isolated_release_title(args: list[str], *, cwd: Path) -> tuple[int, str, str]:
    """Run `python -S -m devops_cli.github.release_title` with `PYTHONPATH=src` and no venv (#8930)."""
    import os
    import subprocess
    import sys

    from tests.support.paths import REPO_ROOT

    env = {
        k: v
        for k, v in os.environ.items()
        if k in {"PATH", "HOME", "SYSTEMROOT", "TEMP", "TMP", "LC_ALL", "LANG"}
    }
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    proc = subprocess.run(
        [sys.executable, "-S", "-m", "devops_cli.github.release_title", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


@pytest.mark.live("python")
def test_release_title_help_lists_config_option_without_venv(tmp_path: Path) -> None:
    """`python -S -m devops_cli.github.release_title --help` lists `--config` and its default (#8930)."""
    code, stdout, stderr = _run_isolated_release_title(["--help"], cwd=tmp_path)

    assert code == 0, stderr
    assert "--config" in stdout
    assert "release-please-config.json" in stdout


@pytest.mark.live("python")
def test_release_title_hidden_type_exits_1_without_venv(tmp_path: Path) -> None:
    """A hidden title type exits 1 under `python -S` with no installed third-party packages (#8930)."""
    import json

    (tmp_path / "release-please-config.json").write_text(json.dumps(CONFIG), encoding="utf-8")
    files = tmp_path / "files.txt"
    files.write_text("src/devops_cli/commands/docs.py\n", encoding="utf-8")

    code, stdout, stderr = _run_isolated_release_title(
        ["--title", "docs(cli): a change", "--files", str(files)],
        cwd=tmp_path,
    )

    assert code == 1
    assert "ModuleNotFoundError" not in stderr
    assert "`docs` ships no release" in stdout


@pytest.mark.live("python")
def test_release_title_release_type_exits_0_without_venv(tmp_path: Path) -> None:
    """A releasable title type exits 0 and prints the release decision under `python -S` (#8930)."""
    import json

    (tmp_path / "release-please-config.json").write_text(json.dumps(CONFIG), encoding="utf-8")
    files = tmp_path / "files.txt"
    files.write_text("src/devops_cli/commands/docs.py\n", encoding="utf-8")

    code, stdout, stderr = _run_isolated_release_title(
        ["--title", "feat(cli): a change", "--files", str(files)],
        cwd=tmp_path,
    )

    assert code == 0, stderr
    assert "ModuleNotFoundError" not in stderr
    assert "ships a release" in stdout
