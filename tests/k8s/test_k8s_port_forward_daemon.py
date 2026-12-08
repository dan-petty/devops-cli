"""Unit tests for Kubernetes background port-forward daemon management."""

from __future__ import annotations

import json
import signal
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from devops_cli.k8s.port_forward_daemon import (
    PortForwardDaemonManager,
    PortForwardInfo,
    get_daemon_manager,
    reset_daemon_manager,
)
from tests.support.fakes.process import FakeChild, ProcessAnswer, ProcessCall, ProcessFake
from tests.support.kubectl_calls import RunningForward
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

_QUIET_SECONDS: float = 0.2
"""How long a test waits to verify that a second spawn does not occur while locked."""
_QUIET_LOCK_SECONDS: float = 0.1
"""How long a test waits to verify that a locked operation does not finish while held."""


def test_port_forward_info_model(process_fake: ProcessFake) -> None:
    """Test PortForwardInfo model serialization and liveness check."""
    child = process_fake.issue_child()
    info = PortForwardInfo(
        pid=child.pid,
        service="svc/argocd-server",
        namespace="argocd",
        local_port=8080,
        remote_port=80,
        address="127.0.0.1",
        stack="infra",
        start_ticks=process_fake.process_start_ticks(child.pid),
    )
    assert info.is_alive is True

    dead_info = PortForwardInfo(
        pid=99999999,
        service="svc/tempo",
        namespace="otel",
        local_port=3200,
        remote_port=3200,
        address="127.0.0.1",
        stack="infra",
        start_ticks=None,
    )
    assert dead_info.is_alive is False


def test_daemon_manager_save_and_list(tmp_path: Path, process_fake: ProcessFake) -> None:
    """Test saving and listing port-forward state file."""
    mgr = PortForwardDaemonManager(state_file=tmp_path / "port_forwards.json")
    child = process_fake.issue_child()
    item = PortForwardInfo(
        pid=child.pid,
        service="svc/ollama",
        namespace="llm",
        local_port=11434,
        remote_port=11434,
        address="127.0.0.1",
        stack="llm",
        start_ticks=process_fake.process_start_ticks(child.pid),
    )
    mgr.save_forwards([item])

    loaded = mgr.list_forwards()
    assert len(loaded) == 1
    assert loaded[0].service == "svc/ollama"
    assert loaded[0].local_port == 11434


def test_daemon_manager_stop_forwards(tmp_path: Path, process_fake: ProcessFake) -> None:
    """Test stopping active port forwards and pruning state file."""
    mgr = PortForwardDaemonManager(state_file=tmp_path / "port_forwards.json")
    child = process_fake.issue_child()
    item = PortForwardInfo(
        pid=child.pid,
        service="svc/grafana",
        namespace="monitoring",
        local_port=8030,
        remote_port=80,
        address="127.0.0.1",
        stack="infra",
        start_ticks=process_fake.process_start_ticks(child.pid),
    )
    mgr.save_forwards([item])

    stopped = mgr.stop_forwards()
    assert (stopped, process_fake.terminated_pids, child.signals) == (
        1,
        [(child.pid, signal.SIGTERM)],
        [signal.SIGTERM],
    )

    remaining = mgr.list_forwards()
    assert len(remaining) == 0


def test_cli_port_forward_status_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cli: Callable[..., Any]
) -> None:
    """Test CLI port-forward status when no daemons are running."""
    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(tmp_path))
    reset_daemon_manager()
    res = cli("k8s", "port-forward-status")
    assert res.exit_code == 0
    assert "No active" in res.output or "Active Kubernetes Port-Forward" in res.output


def test_cli_port_forward_stop(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., Any],
    process_fake: ProcessFake,
) -> None:
    """Test CLI port-forward stop command."""
    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(tmp_path))
    reset_daemon_manager()
    mgr = get_daemon_manager()
    child = process_fake.issue_child()
    item = PortForwardInfo(
        pid=child.pid,
        service="svc/prometheus",
        namespace="monitoring",
        local_port=8090,
        remote_port=9090,
        address="127.0.0.1",
        stack="infra",
        start_ticks=process_fake.process_start_ticks(child.pid),
    )
    mgr.save_forwards([item])

    res = cli("k8s", "port-forward-stop")
    assert res.exit_code == 0
    assert "Terminated" in res.output or "Stopped" in res.output
    assert process_fake.terminated_pids == [(child.pid, signal.SIGTERM)]


def test_daemon_manager_corrupt_state_file(tmp_path: Path) -> None:
    """Test handling of unparseable or corrupt JSON in state file."""
    state_file = tmp_path / "port_forwards.json"
    state_file.write_text("invalid json content {{{", encoding="utf-8")
    mgr = PortForwardDaemonManager(state_file=state_file)
    assert mgr.list_forwards() == []


def test_daemon_manager_stop_filter_and_dead_process(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Test stopping with service filter and pruning dead process records."""
    mgr = PortForwardDaemonManager(state_file=tmp_path / "port_forwards.json")
    dead = process_fake.issue_child(FakeChild(pid=4_194_999, returncode=0))
    live = process_fake.issue_child()
    item1 = PortForwardInfo(
        pid=dead.pid,
        service="svc/grafana",
        namespace="monitoring",
        local_port=8030,
        remote_port=80,
        address="127.0.0.1",
        stack="infra",
        start_ticks=None,
    )
    item2 = PortForwardInfo(
        pid=live.pid,
        service="svc/prometheus",
        namespace="monitoring",
        local_port=8090,
        remote_port=9090,
        address="127.0.0.1",
        stack="infra",
        start_ticks=process_fake.process_start_ticks(live.pid),
    )
    mgr.save_forwards([item1, item2])

    stopped = mgr.stop_forwards(service_filter="grafana")
    assert (stopped, process_fake.terminated_pids) == (0, [])

    # Item2 was preserved because of service_filter
    remaining_raw = json.loads((tmp_path / "port_forwards.json").read_text(encoding="utf-8"))
    assert len(remaining_raw) == 1
    assert remaining_raw[0]["service"] == "svc/prometheus"


def test_a_forward_is_started_in_its_own_session(process_fake: ProcessFake) -> None:
    """`port-forward status` calls these background daemons; that holds only if detached."""
    from devops_cli.commands.k8s import networking

    networking._launch_port_forwards(
        [("otel", "svc/tempo", 3200, 3200)], None, "127.0.0.1", "infra"
    )

    assert [(call.argv[:3], call.detached) for call in process_fake.calls] == [
        (("kubectl", "port-forward", "--address"), True)
    ]


# =============================================================================
# State file locking, atomic saves and reused pids (#961)
# =============================================================================


@pytest.mark.real_sleep
def test_concurrent_launches_keep_both_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake
) -> None:
    """Two `devops k8s port-forward` runs at once both keep their forwards on record (#961).

    Each run read the state file, started its forwards and saved, with no lock. A run that
    read before the other saved wrote its own list over the other's, so those detached
    forwards held their local ports but were never listed or stopped again.
    """
    import threading

    from devops_cli.commands.k8s import networking
    from devops_cli.k8s import port_forward_daemon as module

    state_file = tmp_path / "port_forwards.json"
    # Each run is its own process with its own manager; they share only the state file.
    monkeypatch.setattr(
        module, "get_daemon_manager", lambda: PortForwardDaemonManager(state_file=state_file)
    )
    first_spawning, second_starting, second_spawned = (threading.Event() for _ in range(3))
    handoffs: list[bool] = []

    def spawn(call: ProcessCall) -> RunningForward:
        if "svc/ollama" in call.argv:
            second_spawned.set()
        else:
            first_spawning.set()
            # Without a lock, the second run reads the state file while the first waits here.
            # This short window checks that the second run does not spawn meanwhile, and opens
            # only once the second run has started, so it times the lock, not a thread start-up.
            handoffs.append(second_starting.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS))
            second_spawned.wait(timeout=_QUIET_SECONDS)
        return RunningForward()

    process_fake.answer(lambda _call: True, ProcessAnswer(process=spawn))
    first = threading.Thread(
        target=networking._launch_port_forwards,
        args=([("otel", "svc/tempo", 3200, 3200)], None, "127.0.0.1", "infra"),
    )
    first.start()
    handoffs.append(first_spawning.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS))
    second_starting.set()
    networking._launch_port_forwards(
        [("llm", "svc/ollama", 11434, 11434)], None, "127.0.0.1", "llm"
    )
    first.join(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    listed = PortForwardDaemonManager(state_file=state_file).list_forwards()
    assert (sorted(f.service for f in listed), handoffs) == (
        ["svc/ollama", "svc/tempo"],
        [True, True],
    )


def test_a_failed_save_leaves_the_previous_state_intact(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The state file only changes by a whole-file replace (#961).

    It was rewritten in place, so a read during a save, or a save cut short, saw truncated
    JSON, which reads as no forwards at all, and the next save dropped every record.
    """
    state_file = tmp_path / "port_forwards.json"
    mgr = PortForwardDaemonManager(state_file=state_file)
    child = process_fake.issue_child()
    tempo = PortForwardInfo(
        pid=child.pid,
        service="svc/tempo",
        namespace="otel",
        local_port=3200,
        remote_port=3200,
        start_ticks=process_fake.process_start_ticks(child.pid),
    )
    mgr.save_forwards([tempo])
    before = state_file.read_bytes()

    with (
        patch("os.replace", side_effect=OSError("No space left on device")),
        pytest.raises(OSError, match="No space left"),
    ):
        mgr.save_forwards([tempo, tempo.model_copy(update={"service": "svc/ollama"})])

    assert (state_file.read_bytes(), [f.service for f in mgr.list_forwards()]) == (
        before,
        ["svc/tempo"],
    )


def test_reused_pid_is_neither_listed_nor_signalled(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A recorded pid that now names another process is not a forward (#961).

    The state file outlives container and WSL restarts, and pids are handed out again. A
    record whose pid was live read as a running forward, and `port-forward stop` signalled
    whatever process held that pid. The start time recorded at launch tells them apart.
    """
    state_file = tmp_path / "port_forwards.json"
    mgr = PortForwardDaemonManager(state_file=state_file)
    child = process_fake.issue_child()
    ticks = process_fake.process_start_ticks(child.pid)
    assert ticks is not None
    stale = PortForwardInfo(
        pid=child.pid,
        service="svc/grafana",
        namespace="monitoring",
        local_port=8030,
        remote_port=80,
        start_ticks=ticks + 1,
    )
    mgr.save_forwards([stale])
    listed = mgr.list_forwards()
    mgr.save_forwards([stale])

    stopped = mgr.stop_forwards()

    assert (listed, stopped, process_fake.terminated_pids, child.signals) == ([], 0, [], [])


@pytest.mark.real_sleep
@pytest.mark.parametrize("operation", ["list", "stop"])
def test_listing_and_stopping_wait_for_a_run_holding_the_lock(
    tmp_path: Path, operation: str
) -> None:
    """A list or stop that prunes the state file waits while another run holds its lock (#961).

    Without the lock, a stop during a start saved its list over the starting run's records.
    """
    import threading

    state_file = tmp_path / "port_forwards.json"
    holder = PortForwardDaemonManager(state_file=state_file)
    holder.save_forwards([])
    other = PortForwardDaemonManager(state_file=state_file)
    asking, finished = threading.Event(), threading.Event()
    run = other.list_forwards if operation == "list" else other.stop_forwards

    with holder.locked():
        worker = threading.Thread(target=lambda: (asking.set(), run(), finished.set()))
        worker.start()
        asked = asking.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
        # This short window checks that the run does not finish while the lock is held. It
        # opens only once the run has started, so it times the lock, not a thread start-up.
        waited = not finished.wait(timeout=_QUIET_LOCK_SECONDS)
    worker.join(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    assert (asked, waited, finished.is_set()) == (True, True, True)


def test_a_status_check_with_no_state_file_creates_nothing(tmp_path: Path) -> None:
    """Listing with no state file returns nothing and leaves no directory or lock behind."""
    state_file = tmp_path / "k8s" / "port_forwards.json"

    listed = PortForwardDaemonManager(state_file=state_file).list_forwards()

    assert (listed, state_file.parent.exists()) == ([], False)


def test_default_state_file_resolves_under_data_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When state_file is omitted, PortForwardDaemonManager resolves under data.dir (#1036)."""
    from devops_cli.config.settings import reset_settings_cache

    custom_data = tmp_path / "k8s_data"
    custom_data.mkdir()
    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(custom_data))
    reset_settings_cache()

    mgr = PortForwardDaemonManager()
    assert (
        mgr.state_file.resolve().is_relative_to(custom_data.resolve()),
        mgr.state_file.name,
    ) == (True, "port_forwards.json")


def test_forward_record_saved_at_repo_root_is_listed_from_subdirectory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake
) -> None:
    """A forward saved with cwd at repo root is listed from a subdirectory (#810, #1036)."""
    from devops_cli.config.settings import reset_settings_cache

    custom_data = tmp_path / "shared_data"
    custom_data.mkdir()
    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(custom_data))
    reset_settings_cache()

    mgr1 = PortForwardDaemonManager()
    child = process_fake.issue_child()
    forward = PortForwardInfo(
        pid=child.pid,
        service="monitoring-prom",
        namespace="monitoring",
        local_port=9090,
        remote_port=9090,
        start_ticks=process_fake.process_start_ticks(child.pid),
    )
    with mgr1.locked():
        mgr1.save_forwards([forward])

    sub_dir = tmp_path / "sub"
    sub_dir.mkdir()
    monkeypatch.chdir(sub_dir)

    mgr2 = PortForwardDaemonManager()
    assert (
        mgr1.state_file == mgr2.state_file,
        len(mgr2.list_forwards()),
        mgr2.list_forwards()[0].service,
    ) == (True, 1, "monitoring-prom")


def test_symlink_state_file_is_refused(tmp_path: Path, process_fake: ProcessFake) -> None:
    """A symlink state file is ignored by _read and refused by save_forwards (#810)."""
    target = tmp_path / "real_file.json"
    target.write_text("[]", encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(target)

    mgr = PortForwardDaemonManager(state_file=link)
    child = process_fake.issue_child()
    forward = PortForwardInfo(
        pid=child.pid,
        service="test-svc",
        namespace="default",
        local_port=8080,
        remote_port=8080,
        start_ticks=process_fake.process_start_ticks(child.pid),
    )
    with mgr.locked():
        mgr.save_forwards([forward])

    assert (mgr._read(), target.read_text(encoding="utf-8")) == ([], "[]")


def test_nested_state_file_lock_raises_deadlock_immediately(tmp_path: Path) -> None:
    """Taking the state-file lock again in the same thread fails at once (#8510)."""
    import threading

    from devops_cli.k8s.port_forward_daemon import state_file_lock

    state_file = tmp_path / "port_forwards.json"
    mgr = PortForwardDaemonManager(state_file=state_file)
    mgr.save_forwards([])
    errors: list[BaseException] = []

    def take_twice() -> None:
        try:
            with state_file_lock(state_file), state_file_lock(state_file):
                pass
        except RuntimeError as exc:
            errors.append(exc)

    worker = threading.Thread(target=take_twice, daemon=True)
    worker.start()
    worker.join(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    assert (
        not worker.is_alive(),
        len(errors),
        "Deadlock" in str(errors[0]) if errors else False,
    ) == (True, 1, True)
