"""Tests for `devops devcontainer import-state` (#11372)."""

from __future__ import annotations

import io
import json
import os
import tarfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

OLD = "/workspaces/app"
NEW = "/workspaces/dev/repos/my_app.v2"
SETTINGS = ".claude/settings.json"
OLD_NOTES = ".claude/projects/-workspaces-app/memory"
# The documented folder names of Claude Code (each other character becomes `-`) and of Kilo (the
# name of the checkout and the first 12 digits of `printf %s <path> | sha1sum`).
NEW_NOTES = ".claude/projects/-workspaces-dev-repos-my-app-v2/memory"
OLD_KILO = ".local/share/kilo/memory/app-927df4a80bbe"
NEW_KILO = ".local/share/kilo/memory/my_app.v2-2e2ef2fb9672"
ARCHIVED_AT = 1_700_000_000.5


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty home folder, as on a new workstation."""
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    return folder


def _archive(path: Path, files: dict[str, str]) -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for name, text in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(text.encode())
            member.mtime = ARCHIVED_AT
            tar.addfile(member, io.BytesIO(text.encode()))
    return path


def _files(root: Path) -> dict[str, tuple[bytes, int]]:
    """Each file under `root` with its content and the time of its last change."""
    return {
        path.relative_to(root).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in root.rglob("*")
        if path.is_file()
    }


def _place(home: Path, name: str, text: str, *, age: float) -> Path:
    """Write a file that is `age` seconds older than the archive."""
    path = home / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (ARCHIVED_AT - age, ARCHIVED_AT - age))
    return path


def test_import_puts_the_notes_in_the_folder_of_the_new_checkout(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    archive = _archive(
        tmp_path / "state.tar.gz",
        {
            SETTINGS: "{}",
            f"{OLD_NOTES}/topic.md": "note",
            ".claude/projects/-workspaces-app-two/memory/topic.md": "other project",
            f"{OLD_KILO}/project.md": "kilo",
        },
    )

    result = cli("devcontainer", "import-state", str(archive), "--map", f"{OLD}={NEW}")

    assert result.exit_code == 0, result.output
    assert {name: data.decode() for name, (data, _) in _files(home).items()} == {
        SETTINGS: "{}",
        f"{NEW_NOTES}/topic.md": "note",
        ".claude/projects/-workspaces-app-two/memory/topic.md": "other project",
        f"{NEW_KILO}/project.md": "kilo",
    }


def test_two_maps_do_not_move_one_folder_twice(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    archive = _archive(
        tmp_path / "state.tar.gz",
        {
            f"{OLD_NOTES}/topic.md": "first",
            ".claude/projects/-workspaces-two/memory/topic.md": "second",
        },
    )

    result = cli(
        *("devcontainer", "import-state", str(archive)),
        *("--map", f"{OLD}=/workspaces/two", "--map", f"/workspaces/two={OLD}"),
    )

    assert result.exit_code == 0, result.output
    assert {name: data.decode() for name, (data, _) in _files(home).items()} == {
        ".claude/projects/-workspaces-two/memory/topic.md": "first",
        f"{OLD_NOTES}/topic.md": "second",
    }


def test_import_reads_what_export_writes(
    cli: Callable[..., Any], home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _place(home, f"{OLD_NOTES}/topic.md", "note", age=0)
    archive = tmp_path / "state.tar.gz"
    assert cli("devcontainer", "export-state", str(archive)).exit_code == 0
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.setenv("HOME", str(other))

    result = cli("devcontainer", "import-state", str(archive))

    assert result.exit_code == 0, result.output
    assert _files(other) == _files(home)


def test_a_second_import_changes_no_file(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    _place(home, SETTINGS, "before", age=5)
    archive = _archive(tmp_path / "state.tar.gz", {SETTINGS: "{}", f"{OLD_NOTES}/topic.md": "note"})
    arguments = ("devcontainer", "import-state", str(archive), "--map", f"{OLD}={NEW}")
    assert cli(*arguments).exit_code == 0
    before = _files(tmp_path)

    result = cli(*arguments, "--json")

    assert _files(tmp_path) == before
    assert {row["status"] for row in json.loads(result.output)["files"]} == {"unchanged"}


def test_import_backs_up_a_file_before_it_replaces_it(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    """The first start of an agent writes new settings, so the archive wins over a newer file."""
    _place(home, SETTINGS, "from the first start", age=-60)
    archive = _archive(tmp_path / "state.tar.gz", {SETTINGS: "from the old workstation"})

    result = cli("devcontainer", "import-state", str(archive), "--json")

    payload = json.loads(result.output)
    assert (home / SETTINGS).read_text() == "from the old workstation"
    assert (Path(payload["backup"]) / SETTINGS).read_text() == "from the first start"


def test_import_keeps_a_newer_note_and_replaces_an_older_one(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    newer = _place(home, f"{OLD_NOTES}/newer.md", "newer here", age=-60)
    older = _place(home, f"{OLD_NOTES}/older.md", "older here", age=60)
    archive = _archive(
        tmp_path / "state.tar.gz",
        {f"{OLD_NOTES}/newer.md": "archived", f"{OLD_NOTES}/older.md": "archived"},
    )

    result = cli("devcontainer", "import-state", str(archive))

    assert result.exit_code == 0, result.output
    assert (newer.read_text(), older.read_text()) == ("newer here", "archived")
    assert "newer.md" in result.output


@pytest.mark.parametrize(
    "name",
    [
        "../outside.md",
        "/etc/outside.md",
        ".claude/projects/x/memory/../../../../outside.md",
        ".ssh/authorized_keys",
        ".claude/.credentials.json",
    ],
)
def test_import_refuses_a_member_outside_the_keep_rows(
    cli: Callable[..., Any], home: Path, tmp_path: Path, name: str
) -> None:
    archive = _archive(tmp_path / "state.tar.gz", {SETTINGS: "{}", name: "planted"})
    before = _files(tmp_path)

    result = cli("devcontainer", "import-state", str(archive))

    assert result.exit_code == 1
    assert "outside.md" in result.output or name in result.output
    assert _files(tmp_path) == before


def test_import_refuses_a_link(cli: Callable[..., Any], home: Path, tmp_path: Path) -> None:
    archive = tmp_path / "state.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        member = tarfile.TarInfo(f"{OLD_NOTES}/topic.md")
        member.type = tarfile.SYMTYPE
        member.linkname = "/etc/passwd"
        tar.addfile(member)

    result = cli("devcontainer", "import-state", str(archive))

    assert result.exit_code == 1
    assert _files(home) == {}


@pytest.mark.parametrize(
    ("mapping", "words"),
    [
        ("/workspaces/other=/workspaces/app", "/workspaces/other"),
        ("/workspaces/app", "OLD=NEW"),
        ("app=/workspaces/new", "OLD=NEW"),
        (f"{OLD}=/{'long/' * 60}", "200"),
        (f"{OLD}=/workspaces/app/two", "-workspaces-app-two"),
    ],
    ids=["not-in-archive", "no-new-path", "relative", "too-long", "collision"],
)
def test_import_refuses_a_map_that_loses_notes(
    cli: Callable[..., Any], home: Path, tmp_path: Path, mapping: str, words: str
) -> None:
    archive = _archive(
        tmp_path / "state.tar.gz",
        {
            f"{OLD_NOTES}/topic.md": "note",
            ".claude/projects/-workspaces-app-two/memory/topic.md": "other project",
        },
    )

    result = cli("devcontainer", "import-state", str(archive), "--map", mapping)

    assert result.exit_code == 1
    assert words in result.output
    assert _files(home) == {}


def test_import_dry_run_writes_no_file(cli: Callable[..., Any], home: Path, tmp_path: Path) -> None:
    archive = _archive(tmp_path / "state.tar.gz", {f"{OLD_NOTES}/topic.md": "note"})

    result = cli(
        "devcontainer", "import-state", str(archive), "--map", f"{OLD}={NEW}", "--dry-run", "--json"
    )

    payload = json.loads(result.output)
    assert payload["dry_run"] is True
    assert payload["files"] == [{"path": f"{NEW_NOTES}/topic.md", "status": "added"}]
    assert _files(home) == {}


def test_import_of_a_file_that_is_no_archive_fails(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    archive = tmp_path / "state.tar.gz"
    archive.write_text("no archive", encoding="utf-8")

    result = cli("devcontainer", "import-state", str(archive))

    assert result.exit_code == 1
    assert "state.tar.gz" in result.output
