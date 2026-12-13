"""The SSH key that an infra read uses (#9286).

A runner Job mounts Secret `devops/infra-ssh-key` at a file and names it in
`ANSIBLE_SSH_PRIVATE_KEY_FILE`; a workstation holds its `devops ssh` keys in `ssh.key_dir`. The read
uses the named file first, so a runner Job needs no `devops ssh` key, and the newest key of the
folder else, so a workstation keeps its command.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.config.settings import Settings
from devops_cli.infra.keys import KEY_FILE_VARIABLE, infra_private_key, key_file_from_env

_PREFIX = "ansible"


def _settings(key_dir: Path) -> Settings:
    return Settings(ssh={"key_dir": str(key_dir)})


def _keys(folder: Path) -> Path:
    """A `devops ssh` key folder with one key of the prefix `ansible`."""
    folder.mkdir()
    (folder / "ansible-id_ed25519-20261101").write_text("private\n", encoding="utf-8")
    (folder / "ansible-id_ed25519-20261101.pub").write_text("ssh-ed25519 AAAA\n", encoding="utf-8")
    return folder


def test_the_named_file_is_the_key_of_the_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`ANSIBLE_SSH_PRIVATE_KEY_FILE` gives the key, and the folder of `devops ssh` gives none
    (#9286)."""
    mounted = tmp_path / "mounted"
    mounted.mkdir()
    key = mounted / "id_ed25519"
    key.write_text("private\n", encoding="utf-8")
    monkeypatch.setenv(KEY_FILE_VARIABLE, str(key))

    assert key_file_from_env() == key
    assert infra_private_key(_settings(_keys(tmp_path / "ssh")), _PREFIX) == key


def test_the_newest_key_of_the_folder_is_the_key_when_the_variable_names_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no variable, or a variable that names no file, the read uses the newest key of
    `ssh.key_dir` with the prefix (#9286)."""
    folder = _keys(tmp_path / "ssh")
    missing = tmp_path / "missing"
    monkeypatch.setenv(KEY_FILE_VARIABLE, str(missing))

    assert key_file_from_env() is None
    assert infra_private_key(_settings(folder), _PREFIX) == folder / "ansible-id_ed25519-20261101"


def test_no_key_gives_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty folder and no variable give no key, and the command names the folder and the
    Secret (#9286)."""
    monkeypatch.delenv(KEY_FILE_VARIABLE, raising=False)
    folder = tmp_path / "ssh"
    folder.mkdir()

    assert infra_private_key(_settings(folder), _PREFIX) is None
