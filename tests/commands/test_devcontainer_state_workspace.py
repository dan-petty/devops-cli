"""Tests for the pipe and the workspace files of `devops devcontainer export-state` and
`import-state` (#11581)."""

from __future__ import annotations

import io
import json
import tarfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

NOTE = ".claude/projects/-workspaces-app/memory/MEMORY.md"
WORKSPACE_FILES = (
    "config.yaml",
    "AGENTS.md",
    "CLAUDE.md",
    ".mcp.json",
    ".claude/settings.json",
    ".claude/settings.local.json",
    ".claude/skills/own/SKILL.md",
    ".claude/hooks/check.sh",
    ".vscode/settings.json",
    ".devcontainer/devcontainer.json",
)
OTHER_FILES = (
    ".venv/pyvenv.cfg",
    ".ruff_cache/CACHEDIR.TAG",
    "repos/app/AGENTS.md",
    "notes.txt",
    ".claude/.credentials.json",
    ".claude/projects/-workspaces-app/session.jsonl",
    ".claude/worktrees/one/AGENTS.md",
    ".claude/skills/own/.venv/pyvenv.cfg",
    ".claude/skills/clone/.git/config",
)


def _fill(folder: Path, names: tuple[str, ...]) -> None:
    for name in names:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"content of {name}\n", encoding="utf-8")


def _files(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


@pytest.fixture
def use_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str], Path]:
    """Make a home folder and use it."""
    for name in ("CLAUDE_CONFIG_DIR", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)

    def use(name: str) -> Path:
        folder = tmp_path / name
        folder.mkdir()
        monkeypatch.setenv("HOME", str(folder))
        monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(tmp_path / f"{name}-data"))
        return folder

    return use


@pytest.fixture
def workspace(tmp_path: Path, use_home: Callable[[str], Path]) -> Path:
    """A workspace folder in no git repository, and a home folder with a note."""
    _fill(use_home("home"), (NOTE,))
    folder = tmp_path / "workspace"
    _fill(folder, (*WORKSPACE_FILES, *OTHER_FILES))
    (folder / ".claude/hooks/check.sh").chmod(0o755)
    return folder


def _export(cli: Callable[..., Any], workspace: Path) -> Any:
    result = cli("devcontainer", "export-state", "-", "--workspace", str(workspace))
    assert result.exit_code == 0, result.stderr
    return result


def _names(archive: bytes) -> set[str]:
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        return set(tar.getnames())


def test_an_export_pipes_into_an_import(
    cli: Callable[..., Any], workspace: Path, use_home: Callable[[str], Path], tmp_path: Path
) -> None:
    exported = _export(cli, workspace)
    home, target = use_home("new-home"), tmp_path / "new"
    target.mkdir()

    imported = cli(
        *("devcontainer", "import-state", "-", "--workspace", str(target)),
        input=exported.stdout_bytes,
    )

    assert (imported.exit_code, imported.stdout) == (0, "")
    assert _files(home) == {NOTE: f"content of {NOTE}\n".encode()}
    assert _files(target) == {name: f"content of {name}\n".encode() for name in WORKSPACE_FILES}
    assert (target / ".claude/hooks/check.sh").stat().st_mode & 0o777 == 0o700
    assert "Wrote 11 files" in exported.stderr
    assert "11 added" in imported.stderr


def test_an_export_holds_only_the_named_files_of_a_workspace(
    cli: Callable[..., Any], workspace: Path
) -> None:
    archive = _export(cli, workspace).stdout_bytes

    assert _names(archive) == {NOTE, *(f"workspace/{name}" for name in WORKSPACE_FILES)}


@pytest.mark.parametrize("place", ["repository", "home"])
def test_an_export_adds_nothing_for_a_repository_or_the_home_folder(
    cli: Callable[..., Any], workspace: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    """A repository keeps its own files, and `.claude` of the home folder holds a credential."""
    if place == "repository":
        (workspace / ".git").mkdir()
    else:
        _fill(workspace, (NOTE,))
        monkeypatch.setenv("HOME", str(workspace))

    archive = _export(cli, workspace).stdout_bytes

    assert [name for name in _names(archive) if name.startswith("workspace/")] == []


def test_an_export_names_a_workspace_file_with_a_secret(
    cli: Callable[..., Any], workspace: Path
) -> None:
    secret = "ghp_" + "a1B2c3D4e5" * 3 + "a1B2c3"
    (workspace / ".mcp.json").write_text(f'{{"token": "{secret}"}}\n', encoding="utf-8")

    result = _export(cli, workspace)

    assert "workspace/.mcp.json" not in _names(result.stdout_bytes)
    assert "Left out workspace/.mcp.json" in " ".join(result.stderr.split())
    assert secret not in result.stderr


@pytest.mark.parametrize("options", [[], ["--workspace", "repository"]])
def test_an_import_with_no_folder_for_the_workspace_files_writes_nothing(
    cli: Callable[..., Any],
    workspace: Path,
    use_home: Callable[[str], Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    options: list[str],
) -> None:
    archive = _export(cli, workspace).stdout_bytes
    home, repository = use_home("new-home"), tmp_path / "repository"
    (repository / ".git").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)

    result = cli("devcontainer", "import-state", "-", *options, input=archive)

    assert result.exit_code == 1
    assert "--workspace" in result.output
    assert (_files(home), _files(repository)) == ({}, {})


def test_an_import_keeps_the_settings_of_the_person(
    cli: Callable[..., Any], workspace: Path, tmp_path: Path
) -> None:
    """An import replaces the other files, and keeps a copy of each one."""
    archive = _export(cli, workspace).stdout_bytes
    for name in ("config.yaml", "AGENTS.md"):
        (workspace / name).write_text("mine\n", encoding="utf-8")

    result = cli(
        *("devcontainer", "import-state", "-", "--workspace", str(workspace), "--json"),
        input=archive,
    )

    payload = json.loads(result.stdout)
    status = {file["path"]: file["status"] for file in payload["files"]}
    assert (status["workspace/config.yaml"], status["workspace/AGENTS.md"]) == ("kept", "replaced")
    assert (workspace / "config.yaml").read_text(encoding="utf-8") == "mine\n"
    assert (workspace / "AGENTS.md").read_text(encoding="utf-8") == "content of AGENTS.md\n"
    assert _files(Path(payload["backup"])) == {"workspace/AGENTS.md": b"mine\n"}


def test_an_import_writes_through_no_link_of_a_workspace(
    cli: Callable[..., Any], workspace: Path, tmp_path: Path
) -> None:
    """`devops devcontainer update` links skills to another folder."""
    archive = _export(cli, workspace).stdout_bytes
    outside, target = tmp_path / "outside", tmp_path / "new"
    outside.mkdir()
    (target / ".claude/skills").mkdir(parents=True)
    (target / ".claude/skills/own").symlink_to(outside)

    result = cli(*("devcontainer", "import-state", "-", "--workspace", str(target)), input=archive)

    assert result.exit_code == 0, result.stderr
    assert _files(outside) == {}
    assert "Kept" in result.stderr
