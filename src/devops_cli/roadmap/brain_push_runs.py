"""When the push of the memory notes starts by itself, and what the last push did (#11839).

**The start.** The stdio MCP server starts `devops brain memory push` as a detached process when
`roadmap.brain.memory_push` is true, `roadmap.brain.url` has a value, and no push of the repository
started in the last `DEFAULT_ROADMAP_BRAIN_PUSH_WINDOW_MINUTES` minutes. The process has a session
and streams of its own, so it writes nothing to the server and runs on after it.

**The checkout.** A second checkout of a repository has other notes, and its push would end entries
of the first one. So a start pushes only from the checkout of the last push that did not fail, and a
push by hand sets it. With no such push, a start pushes nothing and asks for one.

**The rules come from the user.** A cloned repository can commit a config file and a rule file, and
the notes of a workstation must not follow them. So the setting, the URL and the path of the private
rules must be the ones of the config of the user. When the user names no private rules by an absolute
path, no start pushes when git tracks the file that the gate finds. Each of these causes gives one
line on the standard error of the server.

**The record.** One file for each repository in the state folder of the user holds the time, the
outcome, the cause and the counts of the last push, and that checkout. It holds no name, title or
text of a note: of an error in the words of the server it keeps the class only, because such an error
can repeat an argument. It says `not finished` before the work starts, so a push that was stopped
stays visible. Only the start and `devops brain status` read it. What a push sends never depends on
it.
"""

from __future__ import annotations

import logging
import math
import sys
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from subprocess import SubprocessError
from typing import TYPE_CHECKING, Final, Literal

from filelock import FileLock, Timeout
from pydantic import AwareDatetime, BaseModel, Field

from devops_cli.config.constants import CONST_DEVOPS_CLI_ENTRY_MODULE, CONST_GIT_DIR_NAME
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_BRAIN_PUSH_LIMIT_SECONDS,
    DEFAULT_ROADMAP_BRAIN_PUSH_WINDOW_MINUTES,
    DEFAULT_ROADMAP_BRAIN_START_GIT_TIMEOUT_SECONDS,
    DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import run_subprocess, spawn_detached
from devops_cli.core.repo import _main_checkout_of, find_repo_root, get_repo_origin_name
from devops_cli.core.untrusted_trees import reading_untrusted_trees
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.roadmap import BrainMemoryError
from devops_cli.lang import MESSAGES
from devops_cli.output import write_json_file
from devops_cli.roadmap.brain_client import state_file
from devops_cli.roadmap.brain_gate import private_rule_file

if TYPE_CHECKING:
    from devops_cli.config.settings import RoadmapBrainConfig
    from devops_cli.roadmap.brain_memory_push import PushResult

logger = logging.getLogger(__name__)

# The arguments of `devops` for the push that a server starts.
AUTOMATIC_PUSH: Final = (
    *("brain", "memory", "push"),
    *("--max-seconds", str(DEFAULT_ROADMAP_BRAIN_PUSH_LIMIT_SECONDS)),
)
# The settings that a start takes from the config of the user only.
_OF_THE_USER: Final = ("memory_push", "url", "private_rules_path")
# What a start can raise. No fault of a push or a pull stops the server. A path in the home
# of an unknown user, such as `~rules.toml`, gives a `RuntimeError`.
START_FAULTS: Final = (OSError, ValueError, RuntimeError, SubprocessError, DevOpsCLIError)

type Outcome = Literal["finished", "stopped", "failed", "not finished"]


class PushRecord(BaseModel):
    """The last push of the notes of a repository. `stopped` is a push that reached its limit or
    that the store took no more from: a later one sends the rest. `checkout` is the one of the last
    push that did not fail, and empty when there was none."""

    checkout: str = ""
    started_at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))
    outcome: Outcome = "not finished"
    cause: str = ""
    counts: dict[str, int] = {}

    @property
    def is_recent(self) -> bool:
        """Whether the push started inside the window. A time that is still to come is of a
        clock that went back, so it holds no start up."""
        window = timedelta(minutes=DEFAULT_ROADMAP_BRAIN_PUSH_WINDOW_MINUTES)
        return timedelta(0) <= datetime.now(UTC) - self.started_at < window

    def is_from(self, root: Path) -> bool:
        """Whether a start pushes the notes of the checkout `root`."""
        return self.checkout == str(root)

    def failed(self, cause: str) -> PushRecord:
        """The record of the same push after a failure."""
        return self.model_copy(update={"outcome": "failed", "cause": cause})


def _record_file(repo: str) -> Path:
    return state_file("memory-push", repo.casefold())


def _write(repo: str, record: PushRecord) -> None:
    write_json_file(_record_file(repo), record.model_dump(mode="json"), mode=0o600)


def last_push(repo: str) -> PushRecord | None:
    """The record of the last push of the notes of `repo`; None when no file tells it."""
    try:
        return PushRecord.model_validate_json(_record_file(repo).read_bytes())
    except OSError, ValueError:
        return None


# ── a push that leaves a record ───────────────────────────────────────────────────────────


def _keep(repo: str, record: PushRecord) -> None:
    """Write `record`. A push goes on when the state folder takes no file."""
    try:
        _write(repo, record)
    except OSError as exc:
        logger.warning("The state of the memory push was not kept: %s", type(exc).__name__)


def recorded_push(root: Path, repo: str, *, max_seconds: float = math.inf) -> PushResult:
    """`push_memory` with a record of its time and its outcome. It raises what the push raises."""
    from devops_cli.roadmap.brain_memory_push import OUTCOMES, push_memory

    before = last_push(repo)
    record = PushRecord(checkout="" if before is None else before.checkout)
    _keep(repo, record)
    try:
        result = push_memory(root, repo, max_seconds=max_seconds)
    except BrainMemoryError as exc:
        _keep(repo, record.failed(str(exc)))
        raise
    outcome: Outcome = "stopped" if result.stopped else "finished"
    counts = {name: result.of(name) for name in OUTCOMES}
    ended = record.model_copy(update={"outcome": outcome, "cause": result.cause, "counts": counts})
    if result.is_failure:
        _keep(repo, ended.failed(result.cause))
    else:
        _keep(repo, ended.model_copy(update={"checkout": str(root)}))
    return result


# ── the start with the stdio server ───────────────────────────────────────────────────────


def memory_checkout(
    *, timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS
) -> tuple[Path, str] | None:
    """The main checkout of the working folder and its repository; None with no origin. A worktree
    has the notes of its main checkout. `timeout` is the limit of git in seconds."""
    root = _main_checkout_of(find_repo_root(Path.cwd()))
    repo = get_repo_origin_name(root, timeout=timeout)
    return None if repo is None else (root, repo)


def own_brain_config() -> RoadmapBrainConfig:
    """`roadmap.brain` as the user set it. The config file of the checkout does not count."""
    with reading_untrusted_trees():
        return load_settings().roadmap.brain


def _is_committed(file: Path) -> bool:
    """Whether git tracks `file` or a link on the way to it, so that a repository chose its text. A
    git that fails counts as yes."""
    limit = DEFAULT_ROADMAP_BRAIN_START_GIT_TIMEOUT_SECONDS
    for path in dict.fromkeys((file.absolute(), file.resolve())):
        for part in (path, *(up for up in path.parents if up.is_symlink())):
            root = next((up for up in part.parents if (up / CONST_GIT_DIR_NAME).exists()), None)
            if root is None:
                continue
            command = ["git", "ls-files", "--error-unmatch", "--", str(part)]
            asked = run_subprocess(command, cwd=root, quiet=True, timeout=limit, local_read=True)
            if asked.returncode != 1:
                return True
    return False


def _pushed_checkout() -> tuple[Path, str] | str:
    """The checkout whose notes a start pushes now, and its repository. Else the line that says why
    there is none, which is empty when nobody turned the push on or a push is recent."""
    settings = load_settings()
    used, own = settings.roadmap.brain, own_brain_config()
    if not any(brain.memory_push and brain.url for brain in (used, own)):
        return ""
    if changed := [name for name in _OF_THE_USER if getattr(used, name) != getattr(own, name)]:
        names = ", ".join(f"roadmap.brain.{name}" for name in changed)
        return MESSAGES.mcp.memory_push_project_config.format(settings=names)
    checkout = memory_checkout(timeout=DEFAULT_ROADMAP_BRAIN_START_GIT_TIMEOUT_SECONDS)
    if checkout is None:
        return ""
    root, repo = checkout
    record = last_push(repo)
    if record is None or not record.checkout:
        return MESSAGES.mcp.memory_push_no_checkout
    if not record.is_from(root):
        return MESSAGES.mcp.memory_push_other_checkout.format(checkout=record.checkout)
    if record.is_recent:
        return ""
    named, rules = used.private_rules_path, private_rule_file(settings)
    # The gate reads a relative path from the working folder, so there each clone has its own file.
    is_chosen = named is not None and named.expanduser().is_absolute()
    if rules is not None and not is_chosen and _is_committed(rules):
        return MESSAGES.mcp.memory_push_committed_rules.format(path=rules)
    return checkout


def due_push() -> str | None:
    """The repository whose notes a start of the stdio server pushes now; None for no push."""
    try:
        checkout = _pushed_checkout()
    except START_FAULTS as exc:
        logger.warning("The start of the memory push was not checked: %s", type(exc).__name__)
        return None
    return None if isinstance(checkout, str) else checkout[1]


def start_due_push() -> str:
    """Start the push that is due, wait for nothing, and give the line that says so, or that says
    why the notes of this checkout do not go. The line is empty when no push is due or another
    server starts it."""
    try:
        checkout = _pushed_checkout()
        if isinstance(checkout, str):
            return checkout
        file = _record_file(checkout[1])
        with FileLock(file.with_suffix(".lock"), mode=0o600, blocking=False):
            record = last_push(checkout[1])
            return "" if record is None or record.is_recent else _start(checkout[1], record)
    except Timeout:
        return ""
    except START_FAULTS as exc:
        return MESSAGES.mcp.memory_push_not_started.format(cause=type(exc).__name__)


def start_command(*arguments: str) -> None:
    """Start `devops` with `arguments` as a detached process in the working folder. A thread waits
    for its end: the server runs on for hours, and a child that nobody waits for stays a zombie."""
    command = (sys.executable, "-P", "-m", CONST_DEVOPS_CLI_ENTRY_MODULE, *arguments)
    child = spawn_detached(command, cwd=Path.cwd(), isolate_env=False)
    threading.Thread(target=child.wait, name="devops-brain-child", daemon=True).start()


def _start(repo: str, before: PushRecord) -> str:
    """Start the push of `repo` after the push `before`. The record comes first: without the time of
    this start, each server would start a push."""
    record = PushRecord(checkout=before.checkout)
    _write(repo, record)
    try:
        start_command(*AUTOMATIC_PUSH)
    except START_FAULTS as exc:
        _write(repo, record.failed(f"The push did not start: {type(exc).__name__}."))
        raise
    return MESSAGES.mcp.memory_push_started


__all__ = [
    "AUTOMATIC_PUSH",
    "START_FAULTS",
    "PushRecord",
    "due_push",
    "last_push",
    "memory_checkout",
    "own_brain_config",
    "recorded_push",
    "start_command",
    "start_due_push",
]
