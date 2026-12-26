"""Tests for `devops devcontainer export-state` (#11372)."""

from __future__ import annotations

import json
import stat
import tarfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

NOTES = ".claude/projects/-workspaces-app/memory"
KILO = ".local/share/kilo/memory/app-0123456789ab"
CREDENTIALS = (
    ".claude/.credentials.json",
    ".claude.json",
    ".ssh/id_ed25519",
    ".kube/config",
    ".local/share/keyrings/login.keyring",
    ".local/share/kilo/auth.json",
)


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A home folder with each `keep` row, a planted file of each `credential` row, and state
    that a new workstation builds again."""
    folder = tmp_path / "home"
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    for name in (
        ".claude/settings.json",
        f"{NOTES}/MEMORY.md",
        f"{NOTES}/topic.md",
        f"{KILO}/project.md",
        f"{KILO}/sessions/one.md",
        ".claude/plugins/installed_plugins.json",
        ".claude/projects/-workspaces-app/session.jsonl",
        *CREDENTIALS,
    ):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"content of {name}\n", encoding="utf-8")
    return folder


def _names(archive: Path) -> set[str]:
    with tarfile.open(archive) as tar:
        return set(tar.getnames())


def test_export_holds_each_keep_row_and_no_credential(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    archive = tmp_path / "state.tar.gz"

    result = cli("devcontainer", "export-state", str(archive))

    assert result.exit_code == 0, result.output
    assert _names(archive) == {
        ".claude/settings.json",
        f"{NOTES}/MEMORY.md",
        f"{NOTES}/topic.md",
        f"{KILO}/project.md",
        f"{KILO}/sessions/one.md",
    }
    assert stat.S_IMODE(archive.stat().st_mode) == 0o600


def test_export_names_what_stays_behind(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    result = cli("devcontainer", "export-state", str(tmp_path / "state.tar.gz"), "--json")

    payload = json.loads(result.output)
    assert {row["path"] for row in payload["credentials"]} == {
        ".claude/.credentials.json",
        ".claude.json",
        ".ssh",
        ".kube/config",
        ".local/share/keyrings",
        ".local/share/kilo/auth.json",
    }
    assert ".claude/plugins" in {row["path"] for row in payload["rebuild"]}
    assert payload["left_out"] == []


def test_export_leaves_out_a_note_with_a_secret_and_names_it(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    secret = "ghp_" + "a1B2c3D4e5" * 3 + "a1B2c3"
    (home / NOTES / "leak.md").write_text(f"line\ntoken {secret}\n", encoding="utf-8")
    archive = tmp_path / "state.tar.gz"

    result = cli("devcontainer", "export-state", str(archive), "--json")

    assert result.exit_code == 0, result.output
    assert f"{NOTES}/leak.md" not in _names(archive)
    left_out = json.loads(result.output)["left_out"]
    assert [row["path"] for row in left_out] == [f"{NOTES}/leak.md"]
    assert "Line 2" in left_out[0]["reason"]
    assert secret not in result.output


@pytest.mark.parametrize(
    "line",
    [
        "The token: `docs/TESTING.md` tells how to run the tests.",
        "The header `x-token=/var/run/secrets/app/token` names a file.",
    ],
)
def test_export_holds_a_note_with_the_path_of_a_document(
    cli: Callable[..., Any], home: Path, tmp_path: Path, line: str
) -> None:
    """The path after the word "token" is no secret, so the note goes into the archive (#11579)."""
    (home / NOTES / "path.md").write_text(f"{line}\n", encoding="utf-8")
    archive = tmp_path / "state.tar.gz"

    result = cli("devcontainer", "export-state", str(archive), "--json")

    assert f"{NOTES}/path.md" in _names(archive)
    assert json.loads(result.output)["left_out"] == []


def test_the_help_of_export_says_why_no_option_includes_a_file(cli: Callable[..., Any]) -> None:
    text = " ".join(cli("devcontainer", "export-state", "--help").output.split())

    assert "No option includes a file that it left out" in text


def test_export_leaves_out_a_link(cli: Callable[..., Any], home: Path, tmp_path: Path) -> None:
    (home / NOTES / "link.md").symlink_to(home / ".ssh" / "id_ed25519")
    archive = tmp_path / "state.tar.gz"

    result = cli("devcontainer", "export-state", str(archive))

    assert f"{NOTES}/link.md" not in _names(archive)
    assert "link.md" in result.output


def test_export_does_not_follow_a_linked_memory_folder(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    """A link to a folder of credentials would put them in the archive."""
    link = home / ".claude/projects/-workspaces-linked/memory"
    link.parent.mkdir()
    link.symlink_to(home / ".ssh")
    archive = tmp_path / "state.tar.gz"

    result = cli("devcontainer", "export-state", str(archive), "--json")

    assert not [name for name in _names(archive) if "linked" in name]
    assert [row["path"] for row in json.loads(result.output)["left_out"]] == [
        ".claude/projects/-workspaces-linked/memory"
    ]


def test_export_reads_the_folders_that_the_environment_names(
    cli: Callable[..., Any], home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The archive uses the default names, so an import finds each file on any workstation."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str((home / ".claude").rename(tmp_path / "claude")))
    monkeypatch.setenv("XDG_DATA_HOME", str((home / ".local/share").rename(tmp_path / "data")))
    archive = tmp_path / "state.tar.gz"

    result = cli("devcontainer", "export-state", str(archive))

    assert result.exit_code == 0, result.output
    assert {".claude/settings.json", f"{KILO}/project.md"} <= _names(archive)


def test_export_dry_run_writes_no_archive(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    archive = tmp_path / "state.tar.gz"

    result = cli("devcontainer", "export-state", str(archive), "--dry-run", "--json")

    payload = json.loads(result.output)
    assert payload["dry_run"] is True
    assert f"{NOTES}/topic.md" in payload["files"]
    assert not archive.exists()


def test_export_keeps_an_archive_that_exists(
    cli: Callable[..., Any], home: Path, tmp_path: Path
) -> None:
    archive = tmp_path / "state.tar.gz"
    archive.write_bytes(b"earlier")

    result = cli("devcontainer", "export-state", str(archive))

    assert result.exit_code == 1
    assert "already exists" in result.output
    assert archive.read_bytes() == b"earlier"


def test_export_of_a_home_with_no_agent_state_fails(
    cli: Callable[..., Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("HOME", str(empty))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    archive = tmp_path / "state.tar.gz"

    result = cli("devcontainer", "export-state", str(archive))

    assert result.exit_code == 1
    assert "no agent state" in result.output
    assert not archive.exists()
