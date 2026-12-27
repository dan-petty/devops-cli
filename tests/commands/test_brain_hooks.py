"""`devops brain hooks install`, which writes and removes the digest plugin of Kilo (#11861).

Each home folder and file is invented. `test_brain_hooks_kilo.py` runs the plugin in the real Kilo.
"""

from __future__ import annotations

import stat
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest
from typer.testing import CliRunner

from devops_cli.main import app

if TYPE_CHECKING:
    from click.testing import Result

SETTINGS: Final = '{ "plugin": [] } // of the user\n'
PLUGIN: Final = "plugins/devops-brain-digest.js"


@pytest.fixture(autouse=True)
def kilo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The config folder of Kilo in an empty home folder, with a config file of the user."""
    folder = tmp_path / "home" / ".config" / "kilo"
    folder.mkdir(parents=True)
    (folder / "kilo.jsonc").write_text(SETTINGS, encoding="utf-8")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    checkout = tmp_path / "widgets"
    checkout.mkdir()
    monkeypatch.chdir(checkout)
    return folder


def _install(*args: str, code: int = 0) -> Result:
    result = CliRunner().invoke(app, ["brain", "hooks", "install", "--harness", "kilo", *args])
    assert result.exit_code == code, result.output
    return result


def _files(folder: Path) -> dict[str, str]:
    return {
        str(file.relative_to(folder)): file.read_text(encoding="utf-8")
        for file in sorted(folder.rglob("*"))
        if file.is_file()
    }


def test_an_install_writes_the_plugin_and_no_other_file(kilo: Path, tmp_path: Path) -> None:
    _install()

    files = _files(tmp_path / "home")
    assert sorted(files) == [f".config/kilo/{name}" for name in ("kilo.jsonc", PLUGIN)]
    assert files[".config/kilo/kilo.jsonc"] == SETTINGS
    assert "experimental.chat.system.transform" in files[f".config/kilo/{PLUGIN}"]
    assert stat.S_IMODE((kilo / PLUGIN).stat().st_mode) == 0o644
    assert _files(tmp_path / "widgets") == {}


def test_an_install_follows_the_config_folder_of_the_user(
    kilo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))

    _install()

    assert list(_files(tmp_path / "config")) == [f"kilo/{PLUGIN}"]
    assert list(_files(kilo)) == ["kilo.jsonc"]


def test_a_second_install_changes_nothing(kilo: Path) -> None:
    _install()
    before = (kilo / PLUGIN).stat()

    result = _install()

    after = (kilo / PLUGIN).stat()
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)
    assert "nothing to change" in result.output


def test_an_install_replaces_an_older_file_of_the_command(kilo: Path) -> None:
    _install()
    text = (kilo / PLUGIN).read_text(encoding="utf-8")
    (kilo / PLUGIN).write_text(f"{text.splitlines()[0]}\nthe text of before\n", encoding="utf-8")

    _install()

    assert (kilo / PLUGIN).read_text(encoding="utf-8") == text


def test_an_uninstall_removes_the_plugin_and_leaves_the_other_files(kilo: Path) -> None:
    (kilo / "plugins").mkdir()
    (kilo / "plugins" / "own.js").write_text("export default {}\n", encoding="utf-8")
    before = _files(kilo)
    _install()

    results = [_install("--uninstall"), _install("--uninstall")]

    assert _files(kilo) == before
    assert ["nothing to change" in result.output for result in results] == [False, True]


@pytest.mark.parametrize("text", [b"", b"export default {}\n", b"\xff\n"])
@pytest.mark.parametrize("option", [[], ["--uninstall"], ["--dry-run"]])
def test_a_file_that_the_command_did_not_write_stays(
    kilo: Path, text: bytes, option: list[str]
) -> None:
    (kilo / PLUGIN).parent.mkdir()
    (kilo / PLUGIN).write_bytes(text)

    result = _install(*option, code=1)

    assert (kilo / PLUGIN).read_bytes() == text
    assert PLUGIN in "".join(result.output.split())


def test_a_dry_run_writes_and_removes_nothing(kilo: Path) -> None:
    before = _files(kilo)
    planned = _install("--dry-run")
    after_plan = _files(kilo)
    _install()
    installed = _files(kilo)

    removal = _install("--uninstall", "--dry-run")

    assert (after_plan, _files(kilo)) == (before, installed)
    assert [PLUGIN in result.output for result in (planned, removal)] == [True, True]


def test_another_harness_is_refused(kilo: Path) -> None:
    """The project files of a checkout hold the hooks of Claude Code and Antigravity."""
    result = CliRunner().invoke(app, ["brain", "hooks", "install", "--harness", "claude-code"])

    assert (result.exit_code, "Invalid value" in result.output) == (2, True)
    assert list(_files(kilo)) == ["kilo.jsonc"]
