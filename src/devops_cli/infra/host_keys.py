"""Scan SSH host keys of the infra inventory nodes into `known_hosts` (#9624).

`devops infra plan` and `devops infra apply` run Ansible with host key checks on. In a runner Job
pod or the infra-drift Workflow pod, the home folder starts empty, so `/home/devops/.ssh` has no
`known_hosts` file. This module runs `ssh-keyscan` for each in-service inventory host, merges the
returned host keys into `known_hosts` while keeping lines of other hosts, and writes the file with
mode `0600`.

Each host of the run must give a key. A task of the run can also delegate to a host outside the
limit, and its host name can be a template, so the scan asks each other in-service host too. One
of them that gives no key stops nothing (#11572): a task that then delegates to it fails at the host
key check of Ansible.
"""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Final

from devops_cli.config.defaults import DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions.infra import InfraReadError
from devops_cli.infra.ansible_facts import AnsibleInventory, is_template
from devops_cli.infra.onboard import in_service_hosts, known_hosts_file
from devops_cli.lang import ERRORS
from devops_cli.security.sanitizer import mask_secrets

logger = logging.getLogger(__name__)

KEYSCAN_COMMAND: Final[str] = "ssh-keyscan"
_HOST_VARIABLES: Final[tuple[str, ...]] = ("ansible_host", "ansible_ssh_host")
_PORT_VARIABLES: Final[tuple[str, ...]] = ("ansible_port", "ansible_ssh_port")
_SSH_PORT: Final[int] = 22
_SSH_DIR_MODE: Final[int] = 0o700
_KNOWN_HOSTS_MODE: Final[int] = 0o600
_KEY_FIELDS: Final[int] = 3


def _ssh_endpoint(host: str, variables: Mapping[str, object]) -> tuple[str, int, str]:
    """The SSH address, port and `known_hosts` host token for `host`."""
    raw_address = next(
        (str(variables[name]) for name in _HOST_VARIABLES if variables.get(name)), host
    )
    address = host if is_template(raw_address) else raw_address
    raw_port = next((variables[name] for name in _PORT_VARIABLES if variables.get(name)), _SSH_PORT)
    port = _SSH_PORT
    if not is_template(raw_port):
        try:
            port = int(str(raw_port))
        except ValueError:
            port = _SSH_PORT
    token = address if port == _SSH_PORT else f"[{address}]:{port}"
    return address, port, token


def keyscan_argv(address: str, port: int = _SSH_PORT) -> list[str]:
    """The `ssh-keyscan` command line for one host, bounded by the Ansible read timeout."""
    argv = [KEYSCAN_COMMAND, "-T", str(int(DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS))]
    if port != _SSH_PORT:
        argv += ["-p", str(port)]
    argv.append(address)
    return argv


def _parse_key_lines(stdout: str) -> list[str]:
    """Non-comment `known_hosts` key lines printed by `ssh-keyscan`."""
    lines: list[str] = []
    for raw in stdout.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if len(stripped.split()) >= _KEY_FIELDS:
            lines.append(stripped)
    return lines


def _scan_host(host: str, address: str, port: int) -> list[str]:
    """Scan one host with `ssh-keyscan` and return its key lines, or raise `InfraReadError`."""
    try:
        result = run_subprocess(
            keyscan_argv(address, port),
            quiet=True,
            timeout=DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        raise InfraReadError(ERRORS.infra.host_key_scan_empty.format(host=host)) from exc
    if result.returncode != 0:
        detail = _last_line(result.stderr or result.stdout)
        raise InfraReadError(
            ERRORS.infra.host_key_scan_failed.format(
                host=host, code=result.returncode, detail=detail
            )
        )
    keys = _parse_key_lines(result.stdout)
    if not keys:
        raise InfraReadError(ERRORS.infra.host_key_scan_empty.format(host=host))
    return keys


def _line_matches_tokens(line: str, tokens: frozenset[str]) -> bool:
    """Whether a `known_hosts` line names any host token in `tokens`."""
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return False
    first_field = stripped.split(None, 1)[0]
    if first_field.startswith("@"):
        parts = stripped.split(None, 2)
        if len(parts) < _KEY_FIELDS:
            return False
        first_field = parts[1]
    hosts = {entry.strip() for entry in first_field.split(",") if entry.strip()}
    return bool(hosts & tokens)


def _lines_of_other_hosts(known_hosts: Path, tokens: frozenset[str]) -> list[str]:
    """The lines of the file `known_hosts` that name no host token in `tokens`."""
    if not known_hosts.is_file():
        return []
    lines = known_hosts.read_text(encoding="utf-8").splitlines()
    return [line for line in lines if not _line_matches_tokens(line, tokens)]


def _write_mode_0600(path: Path, content: str) -> None:
    """Create parent `.ssh` directory with mode 0700 and atomically write `path` with mode 0600."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=_SSH_DIR_MODE)
    fd, tmp_name = tempfile.mkstemp(prefix=".known_hosts-", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        tmp_path.chmod(_KNOWN_HOSTS_MODE)
        tmp_path.replace(path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def write_known_hosts(
    inventory: AnsibleInventory,
    *,
    needed: Collection[str] | None = None,
    offline_group: str | None = None,
    known_hosts: Path | None = None,
) -> Path:
    """Scan every in-service host of `inventory` with `ssh-keyscan` and write `known_hosts` (0600).

    Existing lines for hosts outside the scanned set are kept; stale lines for scanned hosts are
    replaced with the newly scanned keys. When a host of `needed` (default: every host) fails to
    return a key, `InfraReadError` is raised and `known_hosts` is left untouched (or not created).
    Another host that fails keeps its lines, and a warning names it.
    """
    target = known_hosts if known_hosts is not None else known_hosts_file()
    hosts = in_service_hosts(inventory, offline_group)
    if not hosts:
        return target

    scanned_tokens: set[str] = set()
    scanned_lines: list[str] = []
    seen_lines: set[str] = set()

    for host in hosts:
        address, port, token = _ssh_endpoint(host, inventory.hostvars.get(host, {}))
        try:
            keys = _scan_host(host, address, port)
        except InfraReadError as exc:
            if needed is None or host in needed:
                raise
            logger.warning("The run goes on without the key of a host outside it: %s", exc)
            continue
        scanned_tokens.add(token)
        if host != token:
            scanned_tokens.add(host)
        for key_line in keys:
            if key_line not in seen_lines:
                seen_lines.add(key_line)
                scanned_lines.append(key_line)

    merged = [*_lines_of_other_hosts(target, frozenset(scanned_tokens)), *scanned_lines]
    _write_mode_0600(target, "\n".join(merged) + "\n")
    return target


def _last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return mask_secrets(lines[-1]) if lines else ""


__all__ = ["KEYSCAN_COMMAND", "keyscan_argv", "write_known_hosts"]
