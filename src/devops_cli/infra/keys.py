"""The SSH private key of an infra read (#9286).

An infra read signs in to a node with an SSH key. The infra-drift Workflow and the `agent` container
of an infra runner Job mount Secret `devops/infra-ssh-key` at a file and name that file in
`ANSIBLE_SSH_PRIVATE_KEY_FILE`. A person on a workstation makes a key with `devops ssh` in
`ssh.key_dir`. The read uses the named file first, and else the newest key of `ssh.key_dir` that has
the prefix of the repository, so a workstation keeps its `devops ssh` key and a runner Job reads the
mounted one. The onboarding key row keeps `find_newest_key`: it checks that `devops ssh` made a key
on the workstation.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

from devops_cli.config.settings import Settings
from devops_cli.crypto.ssh_keys import find_newest_key

# The variable that names the key file, as the infra-drift Workflow and the runner Job set it.
KEY_FILE_VARIABLE: Final[str] = "ANSIBLE_SSH_PRIVATE_KEY_FILE"


def key_file_from_env() -> Path | None:
    """The file that `ANSIBLE_SSH_PRIVATE_KEY_FILE` names, or none when the variable is unset or
    names no file."""
    named = os.environ.get(KEY_FILE_VARIABLE, "").strip()
    if not named:
        return None
    path = Path(named).expanduser()
    return path if path.is_file() else None


def infra_private_key(settings: Settings, prefix: str | None = None) -> Path | None:
    """The key of an infra read: the file of `ANSIBLE_SSH_PRIVATE_KEY_FILE` when it names a file,
    else the newest managed key of `ssh.key_dir` with `prefix`."""
    return key_file_from_env() or find_newest_key(settings.ssh.key_dir, prefix=prefix)


__all__ = ["KEY_FILE_VARIABLE", "infra_private_key", "key_file_from_env"]
