"""Move the state that agents keep in the home folder to a new workstation (#11372).

`STATE_ROWS` names each piece of state and what a move does with it. An export writes the files of
the `keep` rows to a tar file, under their default names in the home folder. An import accepts only
such files, and writes nothing when it refuses one of them. `WORKSPACE_ROWS` names the files of a
workspace folder that no git repository holds (#11581). The archive keeps them in a folder of
their own.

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
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Final

from devops_cli.core.repo import nearest_checkout, user_data_root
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
_EXECUTABLE_FILE_MODE: Final[int] = 0o700
_OWNER_EXECUTES: Final[int] = 0o100
# The folder of the archive that holds the files of the workspace folder.
_WORKSPACE: Final[str] = "workspace"
# Folders that a tool fills, also inside a folder of a `keep` row, such as a skill with scripts.
_BUILT_FOLDERS: Final[frozenset[str]] = frozenset({".git", ".venv", "__pycache__", "node_modules"})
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
    file that changed here after the export. `keeps_existing` says that it leaves each file that
    exists here.
    """

    kind: StateKind
    root: str
    pattern: str
    reason: str
    keeps_newer: bool = False
    keeps_existing: bool = False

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

# The files of a workspace folder that no repository holds. `.claude` has a row for each part,
# because the folder also holds credentials and transcripts when CLAUDE_CONFIG_DIR names it.
WORKSPACE_ROWS: Final[tuple[StateRow, ...]] = (
    StateRow(
        StateKind.KEEP,
        _WORKSPACE,
        "config.yaml",
        "The settings of devops-cli. Only a person replaces them.",
        keeps_existing=True,
    ),
    *(
        StateRow(StateKind.KEEP, _WORKSPACE, pattern, reason)
        for pattern, reason in (
            ("AGENTS.md", "The instructions of the agents."),
            ("CLAUDE.md", "The instructions of Claude Code."),
            (".mcp.json", "The MCP servers of the workspace."),
            (".claude/settings.json", "The settings of Claude Code for the workspace."),
            (".claude/settings.local.json", "The personal settings of Claude Code."),
            (".claude/agents/**", "The subagents."),
            (".claude/commands/**", "The commands."),
            (".claude/hooks/**", "The hook scripts."),
            (".claude/rules/**", "The rules."),
            (".claude/skills/**", "The skills."),
            (".vscode/**", "The settings of VS Code."),
            (".devcontainer/**", "The definition of the dev container."),
        )
    ),
)


@dataclass(frozen=True)
class StateFile:
    """A file of a `keep` row, with its name in the archive and the time of its last change."""

    name: PurePosixPath
    data: bytes
    mtime: float
    executable: bool = False

    @property
    def mode(self) -> int:
        return _EXECUTABLE_FILE_MODE if self.executable else _PRIVATE_FILE_MODE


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
    KEPT = "kept"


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


def _keep_rows() -> tuple[StateRow, ...]:
    """Each row whose files an archive can hold."""
    return (*rows_of(StateKind.KEEP), *WORKSPACE_ROWS)


def _is_plain_folder(workspace: Path) -> bool:
    """Whether `workspace` is a folder of its own: in no git repository and not the home folder,
    whose files have rows in `STATE_ROWS`."""
    folder = workspace.resolve()
    return folder.is_dir() and nearest_checkout(folder) is None and folder != Path.home().resolve()


def _folder(root: str, workspace: Path | None = None) -> Path:
    """The folder of this workstation that `root` names.

    Raises:
        AgentStateError: `root` is the workspace folder, and `workspace` is no plain folder.
    """
    if root == _WORKSPACE:
        if workspace is None or not _is_plain_folder(workspace):
            raise AgentStateError(ERRORS.devcontainer.state_workspace_missing)
        return workspace
    variable = _ROOT_VARIABLES.get(root)
    return Path((variable and os.environ.get(variable)) or Path.home() / root)


def _first_link(folder: Path, name: PurePosixPath) -> PurePosixPath | None:
    """The first link on the path from `folder` to `name`. `folder` itself can be a link."""
    steps = [*reversed(name.parents), name][1:]
    return next((step for step in steps if (folder / step).is_symlink()), None)


def collect_state(workspace: Path | None = None) -> StateExport:
    """Read each file of the `keep` rows, and the ones of `WORKSPACE_ROWS` when `workspace` is a
    folder that no git repository holds.

    An archive never holds a credential. So a link stays out, because it can lead to one, and so
    does a file with a known form of a secret.

    Raises:
        AgentStateError: an archive can hold no file.
    """
    files: list[StateFile] = []
    left_out: dict[PurePosixPath, str] = {}
    has_workspace = workspace is not None and _is_plain_folder(workspace)
    for row in _keep_rows() if has_workspace else rows_of(StateKind.KEEP):
        folder = _folder(row.root, workspace)
        for path in sorted(folder.glob(row.pattern)):
            name = PurePosixPath(path.relative_to(folder))
            if not _BUILT_FOLDERS.isdisjoint(name.parts):
                continue
            link = _first_link(folder, name)
            if link is not None:
                left_out[row.root / link] = MESSAGES.devcontainer.state_reason_link
            elif path.is_file():
                data = path.read_bytes()
                secret = find_secret(data.decode(errors="replace"))
                if secret is None:
                    stat = path.stat()
                    executable = bool(stat.st_mode & _OWNER_EXECUTES)
                    files.append(StateFile(row.root / name, data, stat.st_mtime, executable))
                else:
                    left_out[row.root / name] = MESSAGES.devcontainer.state_reason_secret.format(
                        line=secret.line, label=secret.label.strip("<>")
                    )
    if not files:
        raise AgentStateError(ERRORS.devcontainer.state_nothing_to_export)
    return StateExport(
        tuple(files), tuple(LeftOut(str(name), reason) for name, reason in left_out.items())
    )


def pack_archive(files: Sequence[StateFile]) -> bytes:
    """The bytes of a tar file with `files`."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for file in files:
            member = tarfile.TarInfo(str(file.name))
            member.size = len(file.data)
            member.mtime = file.mtime
            member.mode = file.mode
            tar.addfile(member, io.BytesIO(file.data))
    return buffer.getvalue()


def write_archive(archive: Path, files: Sequence[StateFile]) -> None:
    """Write `files` to a new tar file that only its owner can read."""
    write_bytes_file(archive, pack_archive(files), mode=_PRIVATE_FILE_MODE)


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
    return next((row for row in _keep_rows() if name.full_match(row.path)), None)


def held_rows(files: Sequence[StateFile]) -> tuple[str, ...]:
    """The path of each `keep` row that has a file in `files`."""
    return tuple(
        row.path for row in _keep_rows() if any(file.name.full_match(row.path) for file in files)
    )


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
        yield StateFile(name, stream.read(), member.mtime, bool(member.mode & _OWNER_EXECUTES))


def read_archive(archive: Path | str, data: bytes | None = None) -> tuple[StateFile, ...]:
    """Read each file of an archive that `pack_archive` made: of `data` when it is given, else of
    the file `archive`.

    Raises:
        AgentStateError: the archive does not read, or it holds a member that no export writes.
    """
    try:
        with tarfile.open(archive, fileobj=None if data is None else io.BytesIO(data)) as tar:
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
        moved.append(replace(file, name=name))
    return moved


def _status(file: StateFile, folder: Path, row: StateRow) -> ImportStatus:
    """What an import does with `file` of `row` in `folder`. It writes through no link of a
    workspace folder, because the link can lead out of the folder."""
    name = file.name.relative_to(row.root)
    target = folder / name
    if row.root == _WORKSPACE and _first_link(folder, name) is not None:
        return ImportStatus.KEPT
    if not target.exists():
        return ImportStatus.ADDED
    if target.read_bytes() == file.data:
        return ImportStatus.UNCHANGED
    if row.keeps_existing:
        return ImportStatus.KEPT
    if row.keeps_newer and target.stat().st_mtime >= file.mtime:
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


def plan_import(
    files: Sequence[StateFile], moves: Sequence[CheckoutMove], workspace: Path | None = None
) -> list[ImportStep]:
    """Find what an import does with each file. Write nothing.

    Raises:
        AgentStateError: a new path is no folder, a move renames no file, two files get one path,
            or the archive holds workspace files and `workspace` cannot take them.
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
        folder = _folder(row.root, workspace)
        target = folder / file.name.relative_to(row.root)
        steps[file.name] = ImportStep(file, target, _status(file, folder, row))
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
            write_bytes_file(step.target, step.file.data, mode=step.file.mode)
            os.utime(step.target, (step.file.mtime, step.file.mtime))
    return backup if replaced else None
