"""Move the state that agents keep in the home folder to a new workstation (#11372).

`STATE_ROWS` names each piece of state and what a move does with it. An export writes the files of
the `keep` rows to a tar file, under their default names in the home folder. An import accepts only
such files, and writes nothing when it refuses one of them.

Claude Code and Kilo name the memory folder of a project from the path of its checkout. A checkout
at a new path therefore reads another folder, and `CheckoutMove` renames the folder of the old path.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import tarfile
import unicodedata
import zlib
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Final

from devops_cli.core.repo import user_data_root
from devops_cli.exceptions.devcontainer import AgentStateError
from devops_cli.lang import ERRORS, MESSAGES
from devops_cli.output import write_bytes_file
from devops_cli.security.sanitizer import find_secret

_CLAUDE: Final[str] = ".claude"
_DATA: Final[str] = ".local/share"
# The variable that moves a folder of the home folder. The archive keeps the default name.
_ROOT_VARIABLES: Final[Mapping[str, str]] = {_CLAUDE: "CLAUDE_CONFIG_DIR", _DATA: "XDG_DATA_HOME"}
_CLAUDE_NAME_MAX_CHARS: Final[int] = 200
_KILO_LABEL_MAX_CHARS: Final[int] = 96
_KILO_HASH_CHARS: Final[int] = 12
_PRIVATE_FILE_MODE: Final[int] = 0o600
_BACKUP_FOLDER: Final[str] = "agent-state-backup"


class StateKind(StrEnum):
    """What a move to a new workstation does with a piece of state."""

    KEEP = "keep"
    REBUILD = "rebuild"
    CREDENTIAL = "credential"


@dataclass(frozen=True)
class StateRow:
    """One piece of agent state: `pattern` in the folder `root` of the home folder.

    The pattern of a `keep` row is a glob of its files. `keeps_newer` says that an import leaves a
    file that changed here after the export.
    """

    kind: StateKind
    root: str
    pattern: str
    reason: str
    keeps_newer: bool = False

    @property
    def path(self) -> str:
        return str(PurePosixPath(self.root, self.pattern))


STATE_ROWS: Final[tuple[StateRow, ...]] = (
    StateRow(StateKind.KEEP, _CLAUDE, "settings.json", "The user settings of Claude Code."),
    StateRow(
        StateKind.KEEP,
        _CLAUDE,
        "projects/*/memory/**",
        "The memory notes of Claude Code.",
        keeps_newer=True,
    ),
    StateRow(
        StateKind.KEEP, _DATA, "kilo/memory/**", "The memory notes of Kilo.", keeps_newer=True
    ),
    StateRow(
        StateKind.REBUILD,
        _CLAUDE,
        "plugins",
        "Claude Code installs the plugins again from the settings.",
    ),
    StateRow(StateKind.REBUILD, "", ".cache", "Each tool fills its cache again."),
    StateRow(
        StateKind.REBUILD, "", "<checkout>/.venv", "`uv sync --all-groups --all-extras` makes it."
    ),
    StateRow(
        StateKind.CREDENTIAL,
        _CLAUDE,
        ".credentials.json",
        "Sign in again: start `claude` and run `/login`.",
    ),
    StateRow(
        StateKind.CREDENTIAL,
        "",
        ".claude.json",
        "It holds the account and the personal MCP servers with their tokens. Sign in, and add "
        "the servers again.",
    ),
    StateRow(StateKind.CREDENTIAL, _DATA, "kilo/auth.json", "Sign in to the providers of Kilo."),
    StateRow(
        StateKind.CREDENTIAL,
        _DATA,
        "keyrings",
        "Make a keyring with `devops devcontainer unlock-keyring`, and store each secret again.",
    ),
    StateRow(StateKind.CREDENTIAL, "", ".ssh", "Move the keys yourself, or make new ones."),
    StateRow(StateKind.CREDENTIAL, "", ".kube/config", "Get the credentials of each cluster."),
)


@dataclass(frozen=True)
class StateFile:
    """A file of a `keep` row, with its name in the archive and the time of its last change."""

    name: PurePosixPath
    data: bytes
    mtime: float


@dataclass(frozen=True)
class LeftOut:
    """A file of a `keep` row that the archive does not hold."""

    path: str
    reason: str


@dataclass(frozen=True)
class StateExport:
    """The files that an archive gets, and the ones that it cannot get."""

    files: tuple[StateFile, ...]
    left_out: tuple[LeftOut, ...]


class ImportStatus(StrEnum):
    """What an import does with one file."""

    ADDED = "added"
    REPLACED = "replaced"
    UNCHANGED = "unchanged"
    KEPT_NEWER = "kept-newer"


@dataclass(frozen=True)
class ImportStep:
    """One file of the archive, its path on this workstation and what the import does with it."""

    file: StateFile
    target: Path
    status: ImportStatus


@dataclass(frozen=True)
class CheckoutMove:
    """The path of a checkout on the old workstation and on this one."""

    old: PurePosixPath
    new: PurePosixPath

    @classmethod
    def parse(cls, text: str) -> CheckoutMove:
        """Read `OLD=NEW`, two absolute paths.

        Raises:
            AgentStateError: the text has another form.
        """
        old, separator, new = text.partition("=")
        if not (separator and old.startswith("/") and new.startswith("/")):
            raise AgentStateError(ERRORS.devcontainer.state_map_form.format(value=text))
        return cls(PurePosixPath(old), PurePosixPath(new))


def rows_of(kind: StateKind) -> tuple[StateRow, ...]:
    """The rows of `STATE_ROWS` with `kind`."""
    return tuple(row for row in STATE_ROWS if row.kind is kind)


def _folder(root: str) -> Path:
    """The folder of this workstation that `root` names."""
    variable = _ROOT_VARIABLES.get(root)
    return Path((variable and os.environ.get(variable)) or Path.home() / root)


def _first_link(folder: Path, name: PurePosixPath) -> PurePosixPath | None:
    """The first link on the path from `folder` to `name`. `folder` itself can be a link."""
    steps = [*reversed(name.parents), name][1:]
    return next((step for step in steps if (folder / step).is_symlink()), None)


def collect_state() -> StateExport:
    """Read each file of the `keep` rows.

    An archive never holds a credential. So a link stays out, because it can lead to one, and so
    does a file with a known form of a secret.
    """
    files: list[StateFile] = []
    left_out: dict[PurePosixPath, str] = {}
    for row in rows_of(StateKind.KEEP):
        folder = _folder(row.root)
        for path in sorted(folder.glob(row.pattern)):
            name = PurePosixPath(path.relative_to(folder))
            link = _first_link(folder, name)
            if link is not None:
                left_out[row.root / link] = MESSAGES.devcontainer.state_reason_link
            elif path.is_file():
                data = path.read_bytes()
                secret = find_secret(data.decode(errors="replace"))
                if secret is None:
                    files.append(StateFile(row.root / name, data, path.stat().st_mtime))
                else:
                    left_out[row.root / name] = MESSAGES.devcontainer.state_reason_secret.format(
                        line=secret.line, label=secret.label.strip("<>")
                    )
    return StateExport(
        tuple(files), tuple(LeftOut(str(name), reason) for name, reason in left_out.items())
    )


def write_archive(archive: Path, files: Sequence[StateFile]) -> None:
    """Write `files` to a new tar file that only its owner can read."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for file in files:
            member = tarfile.TarInfo(str(file.name))
            member.size = len(file.data)
            member.mtime = file.mtime
            member.mode = _PRIVATE_FILE_MODE
            tar.addfile(member, io.BytesIO(file.data))
    write_bytes_file(archive, buffer.getvalue(), mode=_PRIVATE_FILE_MODE)


def _claude_folder(checkout: PurePosixPath) -> str:
    """The name that Claude Code gives to the project folder of a checkout.

    Raises:
        AgentStateError: Claude Code cuts the name and adds a hash that it does not document.
    """
    name = re.sub(r"[^a-zA-Z0-9]", "-", str(checkout))
    if len(name) > _CLAUDE_NAME_MAX_CHARS:
        raise AgentStateError(
            ERRORS.devcontainer.state_path_too_long.format(
                path=checkout, limit=_CLAUDE_NAME_MAX_CHARS
            )
        )
    return name


def _kilo_folder(checkout: PurePosixPath) -> str:
    """The name that Kilo gives to the memory folder of a checkout."""
    label = re.sub(r"[^\w.-]+", "_", unicodedata.normalize("NFKC", checkout.name)).strip("_")
    digest = hashlib.sha1(str(checkout).encode(), usedforsecurity=False).hexdigest()
    return f"{label[:_KILO_LABEL_MAX_CHARS] or 'project'}-{digest[:_KILO_HASH_CHARS]}"


# The folders of the archive that hold one folder for each project, and the rule for its name.
_PROJECT_FOLDERS: Final[tuple[tuple[PurePosixPath, Callable[[PurePosixPath], str]], ...]] = (
    (PurePosixPath(_CLAUDE, "projects"), _claude_folder),
    (PurePosixPath(_DATA, "kilo/memory"), _kilo_folder),
)


def _keep_row(name: PurePosixPath) -> StateRow | None:
    """The `keep` row that `name` belongs to. A name that can leave its folder belongs to none."""
    if name.is_absolute() or ".." in name.parts:
        return None
    return next((row for row in rows_of(StateKind.KEEP) if name.full_match(row.path)), None)


def _read_members(tar: tarfile.TarFile) -> Iterator[StateFile]:
    """Each member of the archive.

    Raises:
        AgentStateError: a member is no regular file, or it belongs to no `keep` row.
    """
    for member in tar:
        name = PurePosixPath(member.name)
        stream = tar.extractfile(member) if member.isreg() else None
        if stream is None or _keep_row(name) is None:
            raise AgentStateError(
                ERRORS.devcontainer.state_member_refused.format(member=member.name)
            )
        yield StateFile(name, stream.read(), member.mtime)


def read_archive(archive: Path) -> tuple[StateFile, ...]:
    """Read each file of an archive that `write_archive` wrote.

    Raises:
        AgentStateError: the archive does not read, or it holds a member that no export writes.
    """
    try:
        with tarfile.open(archive) as tar:
            return tuple(_read_members(tar))
    except (tarfile.TarError, zlib.error, EOFError, OSError) as exc:
        raise AgentStateError(
            ERRORS.devcontainer.state_archive_unreadable.format(path=archive, reason=exc)
        ) from exc


def _move(files: Sequence[StateFile], moves: Sequence[CheckoutMove]) -> list[StateFile]:
    """Rename the project folders of each moved checkout.

    Raises:
        AgentStateError: no file is in a project folder of an old path.
    """
    folders: dict[PurePosixPath, PurePosixPath] = {}
    for move in moves:
        renames = {root / name(move.old): root / name(move.new) for root, name in _PROJECT_FOLDERS}
        if not any(file.name.is_relative_to(old) for file in files for old in renames):
            raise AgentStateError(ERRORS.devcontainer.state_map_unused.format(path=move.old))
        folders |= renames
    moved = []
    for file in files:
        old = next((parent for parent in file.name.parents if parent in folders), None)
        name = file.name if old is None else folders[old] / file.name.relative_to(old)
        moved.append(StateFile(name, file.data, file.mtime))
    return moved


def _status(file: StateFile, target: Path, *, keeps_newer: bool) -> ImportStatus:
    if not target.exists():
        return ImportStatus.ADDED
    if target.read_bytes() == file.data:
        return ImportStatus.UNCHANGED
    if keeps_newer and target.stat().st_mtime >= file.mtime:
        return ImportStatus.KEPT_NEWER
    return ImportStatus.REPLACED


# The `keep` rows of memory notes, and the folder inside each row that holds the notes of one
# project.
_MEMORY_FOLDERS: Final[Mapping[str, str]] = {
    "projects/*/memory/**": "projects/*/memory",
    "kilo/memory/**": "kilo/memory/*",
}


def _memory_folder(row: StateRow, name: PurePosixPath) -> PurePosixPath | None:
    """The memory folder of `name` in `row`, or None when `row` keeps no memory notes."""
    folder = _MEMORY_FOLDERS.get(row.pattern)
    if folder is None:
        return None
    parts = name.relative_to(row.root).parts[: len(PurePosixPath(folder).parts)]
    return PurePosixPath(row.root, *parts)


def target_memory_folders(steps: Sequence[ImportStep]) -> tuple[Path, ...]:
    """Each memory folder that gets a planned file, once, sorted by path."""
    folders: set[Path] = set()
    for step in steps:
        row = _keep_row(step.file.name)
        folder = None if row is None else _memory_folder(row, step.file.name)
        if row is not None and folder is not None:
            folders.add(_folder(row.root) / folder.relative_to(row.root))
    return tuple(sorted(folders))


def plan_import(files: Sequence[StateFile], moves: Sequence[CheckoutMove]) -> list[ImportStep]:
    """Find what an import does with each file. Write nothing.

    Raises:
        AgentStateError: a new path is no folder, a move renames no file, or two files get one
            path.
    """
    for move in moves:
        if not Path(move.new).is_dir():
            raise AgentStateError(ERRORS.devcontainer.state_map_missing_new.format(path=move.new))
    steps: dict[PurePosixPath, ImportStep] = {}
    for file in _move(files, moves):
        if file.name in steps:
            raise AgentStateError(ERRORS.devcontainer.state_path_twice.format(path=file.name))
        row = _keep_row(file.name)
        if row is None:
            raise AgentStateError(ERRORS.devcontainer.state_member_refused.format(member=file.name))
        target = _folder(row.root) / file.name.relative_to(row.root)
        status = _status(file, target, keeps_newer=row.keeps_newer)
        steps[file.name] = ImportStep(file, target, status)
    return list(steps.values())


def apply_import(steps: Sequence[ImportStep]) -> Path | None:
    """Write each added and replaced file. Return the folder that holds the replaced files.

    Each file gets the time of its last change on the old workstation, so that a later import can
    compare the two.
    """
    replaced = [step for step in steps if step.status is ImportStatus.REPLACED]
    backup = user_data_root() / _BACKUP_FOLDER / f"{datetime.now(UTC):%Y%m%d-%H%M%S-%f}"
    for step in replaced:
        write_bytes_file(backup / step.file.name, step.target.read_bytes(), mode=_PRIVATE_FILE_MODE)
    for step in steps:
        if step.status in {ImportStatus.ADDED, ImportStatus.REPLACED}:
            write_bytes_file(step.target, step.file.data, mode=_PRIVATE_FILE_MODE)
            os.utime(step.target, (step.file.mtime, step.file.mtime))
    return backup if replaced else None
