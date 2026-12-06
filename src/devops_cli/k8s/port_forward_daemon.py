"""Background daemon process management for Kubernetes port-forwarding."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from filelock import FileLock
from pydantic import BaseModel, Field

from devops_cli.core.process import process_is_running, terminate_process_group
from devops_cli.output.file_writer import write_json_file

logger = logging.getLogger(__name__)


@contextmanager
def state_file_lock(state_file: Path) -> Iterator[None]:
    """Hold the exclusive lock on the `.lock` file beside `state_file`.

    Not reentrant: a thread that takes the lock again, while it holds it, gets a `RuntimeError`
    at once, where a plain file lock would wait on itself.
    """
    state_file.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(state_file.with_suffix(".lock"), mode=0o600):
        yield


class PortForwardInfo(BaseModel):
    """Metadata tracking a running background port-forward process."""

    pid: int
    service: str
    namespace: str
    local_port: int
    remote_port: int
    address: str = "127.0.0.1"
    stack: str = "infra"
    started_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    # When the process started, from `process_start_ticks`; None where /proc cannot be read.
    start_ticks: int | None

    @property
    def is_alive(self) -> bool:
        """Check whether the recorded forward is still running."""
        return process_is_running(self.pid, self.start_ticks)


def _running(forwards: list[PortForwardInfo]) -> list[PortForwardInfo]:
    """Keep the forwards whose process is still running, never pid 0 or 1."""
    return [forward for forward in forwards if forward.pid > 1 and forward.is_alive]


class PortForwardDaemonManager:
    """Manages the lifecycle and state persistence of background kubectl port-forwards.

    Every change to the state file reads it, changes the list and saves it. Two runs doing
    that at once, such as `port-forward -s infra` beside `-s llm`, would each save over the
    other's records, so each sequence holds `locked()` from its load to its save.
    """

    def __init__(self, state_file: Path | None = None) -> None:
        from devops_cli.core.repo import resolve_store_path

        self.state_file = resolve_store_path("k8s/port_forwards.json", state_file)

    @contextmanager
    def locked(self) -> Iterator[None]:
        """Hold the exclusive lock on the state file (`state_file_lock`)."""
        with state_file_lock(self.state_file):
            yield

    def _read(self) -> list[PortForwardInfo]:
        """Return every recorded forward, running or not."""
        if not self.state_file.is_file() or self.state_file.is_symlink():
            return []

        try:
            raw = json.loads(self.state_file.read_text(encoding="utf-8"))
            return [PortForwardInfo(**item) for item in raw]
        except Exception as exc:
            logger.debug("Failed reading port-forward state file: %s", exc)
            return []

    def load_forwards(self) -> list[PortForwardInfo]:
        """Return the recorded forwards that are still running. Call it under `locked()`."""
        return _running(self._read())

    def save_forwards(self, forwards: list[PortForwardInfo]) -> None:
        """Replace the state file with a new one in a single step. Call it under `locked()`."""
        if self.state_file.is_symlink():
            logger.warning("Refusing to write port-forward state to symlink: %s", self.state_file)
            return
        write_json_file(self.state_file, forwards, atomic=True)

    def list_forwards(self) -> list[PortForwardInfo]:
        """Return the running forwards, dropping the records of any that have stopped.

        With no state file there is nothing to prune, so a status check creates no directory
        or lock file where it runs.
        """
        if not self.state_file.is_file():
            return []
        with self.locked():
            recorded = self._read()
            running = _running(recorded)
            if len(running) != len(recorded):
                self.save_forwards(running)
            return running

    def stop_forwards(self, service_filter: str | None = None) -> int:
        """Terminate active port-forward processes matching optional service filter."""
        with self.locked():
            stopped_count = 0
            remaining: list[PortForwardInfo] = []

            for f in self.load_forwards():
                if service_filter and service_filter.lower() not in f.service.lower():
                    remaining.append(f)
                    continue

                if terminate_process_group(f.pid, start_ticks=f.start_ticks):
                    stopped_count += 1

            self.save_forwards(remaining)
            return stopped_count


_GLOBAL_DAEMON_MANAGER: PortForwardDaemonManager | None = None


def get_daemon_manager() -> PortForwardDaemonManager:
    """Return singleton PortForwardDaemonManager instance."""
    global _GLOBAL_DAEMON_MANAGER
    if _GLOBAL_DAEMON_MANAGER is None:
        _GLOBAL_DAEMON_MANAGER = PortForwardDaemonManager()
    return _GLOBAL_DAEMON_MANAGER


def reset_daemon_manager() -> None:
    """Drop the global PortForwardDaemonManager singleton."""
    global _GLOBAL_DAEMON_MANAGER
    _GLOBAL_DAEMON_MANAGER = None
