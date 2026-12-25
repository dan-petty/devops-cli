"""Back up the agent state to a restic repository, and read it back (#11581).

restic encrypts each snapshot on this workstation. It reads the archive from the standard output of
`devops devcontainer export-state -`, so a snapshot holds the files of an export and no credential.

A record in the home folder holds the time of the last backup of each workspace folder and the fault
of the last run. The daily backup runs detached, with no terminal, so the next container start reads
its fault there. A restore reads the newest snapshot, so no daily backup may put a state after a loss
before it. A new home folder has no record, and its first backup is a step of a person. A daily
backup also stops when it would hold no file of a row that the newest snapshot holds.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final, cast

from filelock import FileLock, Timeout
from pydantic import AwareDatetime, BaseModel

from devops_cli.config.commands import BIN_RESTIC
from devops_cli.config.constants import CONST_DEVOPS_CLI_ENTRY_MODULE, CONST_DEVTOOLS_IMAGE
from devops_cli.config.defaults import (
    DEFAULT_AGENT_STATE_BACKUP_INTERVAL_HOURS,
    DEFAULT_AGENT_STATE_BACKUP_TIMEOUT_SECONDS,
)
from devops_cli.config.settings import (
    Settings,
    get_devcontainer_backup_access_key_id,
    get_devcontainer_backup_password,
    get_devcontainer_backup_secret_access_key,
    load_settings,
)
from devops_cli.core.binaries import require_binary
from devops_cli.core.process import run_subprocess, spawn_detached
from devops_cli.core.repo import user_data_root
from devops_cli.devcontainer.agent_state import StateExport, StateFile, collect_state, held_rows
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.devcontainer import AgentStateError
from devops_cli.lang import ERRORS, MESSAGES
from devops_cli.output import write_json_file

ARCHIVE_NAME: Final[str] = "agent-state.tar.gz"
_RECORD_NAME: Final[str] = "agent-state-backup-{workspace}.json"
# The host name of each snapshot. A container gets a new host name with each rebuild, and a
# retention rule of restic keeps the snapshots of each host apart.
_SNAPSHOT_HOST: Final[str] = "agent-state"
_S3_PREFIX: Final[str] = "s3:"
_EXIT_NO_REPOSITORY: Final[int] = 10
# The export under restic reads the first two, and restic reads the others.
_PASSED_VARIABLES: Final[frozenset[str]] = frozenset(
    {"CLAUDE_CONFIG_DIR", "XDG_DATA_HOME", "XDG_CACHE_HOME", "SSL_CERT_FILE", "SSL_CERT_DIR"}
)
INIT_ARGUMENTS: Final[tuple[str, ...]] = ("init",)
DUMP_ARGUMENTS: Final[tuple[str, ...]] = (
    *("dump", "--host", _SNAPSHOT_HOST),
    *("latest", f"/{ARCHIVE_NAME}"),
)


class BackupRecord(BaseModel):
    """The time of the last backup or restore with the rows that its snapshot holds, and the fault
    of the last backup if it failed."""

    last: AwareDatetime | None = None
    rows: tuple[str, ...] = ()
    fault: str | None = None

    @property
    def due(self) -> bool:
        """Whether the last backup is older than one day."""
        interval = timedelta(hours=DEFAULT_AGENT_STATE_BACKUP_INTERVAL_HOURS)
        return self.last is None or datetime.now(UTC) - self.last >= interval


def _devops(*arguments: str) -> tuple[str, ...]:
    """The argv of a `devops devcontainer` command with this interpreter."""
    return (sys.executable, "-P", "-m", CONST_DEVOPS_CLI_ENTRY_MODULE, "devcontainer", *arguments)


def backup_arguments(workspace: Path) -> tuple[str, ...]:
    """The arguments of restic that make a snapshot of the state with `workspace`."""
    return (
        *("backup", "--quiet", "--host", _SNAPSHOT_HOST),
        *("--stdin-filename", ARCHIVE_NAME, "--stdin-from-command", "--"),
        *_devops("export-state", "-", "--workspace", str(workspace)),
    )


def _record_file(workspace: Path) -> Path:
    digest = hashlib.sha256(str(workspace.resolve()).encode()).hexdigest()
    return user_data_root() / _RECORD_NAME.format(workspace=digest[:12])


def _read_record(file: Path) -> BackupRecord:
    try:
        return BackupRecord.model_validate_json(file.read_bytes())
    except OSError, ValueError:
        return BackupRecord()


def _write_record(file: Path, record: BackupRecord) -> None:
    write_json_file(file, record.model_dump(mode="json"), mode=0o600)


def _write_fault(file: Path, record: BackupRecord, fault: str) -> None:
    _write_record(file, record.model_copy(update={"fault": fault}))


def record_success(workspace: Path, files: Sequence[StateFile]) -> None:
    """Record a backup or a restore of a snapshot with `files`, which starts the daily backups of
    `workspace`."""
    record = BackupRecord(last=datetime.now(UTC), rows=held_rows(files))
    _write_record(_record_file(workspace), record)


def _repository(settings: Settings) -> str:
    repository = settings.devcontainer.backup_repository
    if not repository:
        raise AgentStateError(ERRORS.devcontainer.backup_no_repository)
    return repository


def _environment(settings: Settings) -> dict[str, str]:
    """The variables that give restic its repository and the credentials.

    Raises:
        AgentStateError: a credential has no value.
    """
    repository = _repository(settings)
    secrets = {
        "RESTIC_PASSWORD": (
            "devcontainer.backup_password",
            get_devcontainer_backup_password(settings),
        )
    }
    if repository.startswith(_S3_PREFIX):
        secrets["AWS_ACCESS_KEY_ID"] = (
            "devcontainer.backup_access_key_id",
            get_devcontainer_backup_access_key_id(settings),
        )
        secrets["AWS_SECRET_ACCESS_KEY"] = (
            "devcontainer.backup_secret_access_key",
            get_devcontainer_backup_secret_access_key(settings),
        )
    missing = [key for key, value in secrets.values() if not value]
    if missing:
        raise AgentStateError(
            ERRORS.devcontainer.backup_no_credential.format(keys=", ".join(missing))
        )
    return {
        "RESTIC_REPOSITORY": repository,
        **{name: value for name, (_key, value) in secrets.items() if value},
    }


def _fault(returncode: int, stderr: bytes) -> str:
    """What restic says about a failed command."""
    if returncode == _EXIT_NO_REPOSITORY:
        return ERRORS.devcontainer.backup_repository_missing
    lines = [line.strip() for line in stderr.decode(errors="replace").splitlines() if line.strip()]
    said = next((line for line in lines if line.startswith("Fatal:")), "".join(lines[-1:]))
    return ERRORS.devcontainer.backup_failed.format(code=returncode, reason=said.rstrip("."))


def _restic(arguments: Sequence[str]) -> bytes:
    """Run restic and return its standard output. Only its environment holds the credentials.

    Raises:
        DependencyError: restic is not installed.
        AgentStateError: a credential is missing, or restic fails or does not end in time.
    """
    hint = MESSAGES.devcontainer.restic_install_hint.format(image=CONST_DEVTOOLS_IMAGE)
    require_binary(BIN_RESTIC, install_hint=hint)
    try:
        result = run_subprocess(
            [BIN_RESTIC, *arguments],
            env=_environment(load_settings()),
            extra_allowed_env=_PASSED_VARIABLES,
            text=False,
            quiet=True,
            timeout=DEFAULT_AGENT_STATE_BACKUP_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        raise AgentStateError(
            ERRORS.devcontainer.backup_no_answer.format(seconds=exc.timeout)
        ) from exc
    # With `text=False` the runner gives bytes, as the type of its result does not say.
    stdout, stderr = cast("tuple[bytes, bytes]", (result.stdout, result.stderr))
    if result.returncode:
        raise AgentStateError(_fault(result.returncode, stderr))
    return stdout


def _check_loss(record: BackupRecord, export: StateExport) -> None:
    """Stop a daily backup of a lost state.

    Raises:
        AgentStateError: `export` holds no file of a row that the newest snapshot holds.
    """
    lost = sorted(set(record.rows).difference(held_rows(export.files)))
    if lost:
        raise AgentStateError(ERRORS.devcontainer.backup_loses.format(paths=", ".join(lost)))


def back_up(workspace: Path, *, init: bool = False, daily: bool = False) -> StateExport | None:
    """Make a snapshot of the agent state with the files of `workspace`, and record the result.

    `init` makes the repository first. `daily` makes no snapshot and returns None when the last one
    is less than one day old, and it stops when files of the last one are gone.

    Raises:
        DevOpsCLIError: another backup runs, the state is empty, a daily backup finds a loss, or
            restic cannot make a snapshot.
    """
    _repository(load_settings())
    file = _record_file(workspace)
    file.parent.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(file.with_suffix(".lock"), mode=0o600, blocking=False):
            record = _read_record(file)
            if daily and not record.due:
                return None
            # This fault stays when the container stops before the backup ends.
            _write_fault(file, record, ERRORS.devcontainer.backup_unfinished)
            try:
                export = collect_state(workspace)
                if daily:
                    _check_loss(record, export)
                if init:
                    _restic(INIT_ARGUMENTS)
                _restic(backup_arguments(workspace))
            except DevOpsCLIError as exc:
                _write_fault(file, record, str(exc))
                raise
            record_success(workspace, export.files)
            return export
    except Timeout as exc:
        raise AgentStateError(ERRORS.devcontainer.backup_runs) from exc


def latest_archive() -> bytes:
    """The archive of the newest snapshot."""
    return _restic(DUMP_ARGUMENTS)


def start_due_backup(workspace: Path) -> list[str]:
    """Start a detached backup when the last one is older than one day. Wait for nothing."""
    record = _read_record(_record_file(workspace))
    if not load_settings().devcontainer.backup_repository or record.last is None or not record.due:
        return []
    command = _devops("backup-state", "--daily", "--workspace", str(workspace))
    spawn_detached(command, cwd=workspace, isolate_env=False)
    return [MESSAGES.devcontainer.backup_started]


def daily_backup(workspace: Path, *, keyring_locked: Callable[[], bool]) -> list[str]:
    """What a container start does for the backup: give at most one warning, then start a due
    backup. A backup cannot read its credentials from a locked keyring, so it then waits for
    `devops devcontainer unlock-keyring`."""
    if not load_settings().devcontainer.backup_repository:
        return []
    text = MESSAGES.devcontainer
    record = _read_record(_record_file(workspace))
    if record.last is None:
        return [text.backup_never]
    warnings = [text.backup_fault.format(fault=record.fault)] if record.fault else []
    if record.due and keyring_locked():
        return [*warnings, text.backup_waits]
    return [*warnings, *start_due_backup(workspace)]
