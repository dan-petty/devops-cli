"""`devops k8s tunnel`: the local end of the Kubernetes API route at `k8s.<domain>` (#1641).

cloudflared is never started. `ProcessFake` answers the login and records the detached forward,
and answers the forward with a stand-in the test starts itself: `git hash-object --stdin`, in a
session of its own, which waits on its standard input as a listener waits for connections. A
socket the test binds stands in for cloudflared's listener.
"""

from __future__ import annotations

import signal
import socket
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.defaults import DEFAULT_REST_HOST
from devops_cli.k8s.service import KubernetesService
from devops_cli.k8s.tunnel import TunnelRecord, load_tunnel, tunnel_state_file
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.kubernetes import FAKE_CONTEXT, FakeCluster, FakeVersion, api_exception
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.kubectl_calls import RunningForward
from tests.support.tcp_probe import TcpProbe

_HOST = "k8s.example.com"


class _RefusingVersion(FakeVersion):
    """An API server that answers `/version` with 401, as it does for a refused credential."""

    def get_code(self, **kwargs: Any) -> Any:
        self._record("get_code", kwargs)
        raise api_exception(401, "Unauthorized")


class _Listener:
    """A loopback port that refuses connections until `open`, as cloudflared's listener does."""

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.port: int = sock.getsockname()[1]

    def open(self) -> None:
        self.sock.listen()

    def opened_by(self, process: RunningForward) -> Callable[[ProcessCall], RunningForward]:
        """A `spawn_detached` answer: the forward starts, so the port accepts connections."""

        def start(call: ProcessCall) -> RunningForward:
            self.open()
            return process

        return start


@pytest.fixture
def listener() -> Iterator[_Listener]:
    """A bound loopback port, not yet accepting connections."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((DEFAULT_REST_HOST, 0))
        yield _Listener(sock)


def _forward_calls(fake: ProcessFake) -> list[tuple[str, ...]]:
    return [call.argv for call in fake.calls if call.detached]


def _is_tcp_forward(argv: tuple[str, ...]) -> bool:
    return argv[1:3] == ("access", "tcp")


def test_start_refuses_an_unset_tunnel_host(
    cli: Callable[..., Any], config: Callable[..., Path], process_fake: ProcessFake
) -> None:
    """With no `k8s.tunnel_host`, start names the setting and starts nothing."""
    config(k8s={"tunnel_host": None})

    result = cli("k8s", "tunnel", "start")

    assert (result.exit_code != 0, "k8s.tunnel_host" in result.output, process_fake.calls) == (
        True,
        True,
        [],
    )


def test_start_logs_in_then_starts_one_detached_forward(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    process_fake: ProcessFake,
    listener: _Listener,
) -> None:
    """The login runs first with the terminal attached, then one forward starts in its own session."""
    config(k8s={"tunnel_host": _HOST})
    forward_child = RunningForward()
    process_fake.answer(
        lambda call: _is_tcp_forward(call.argv),
        ProcessAnswer(process=listener.opened_by(forward_child)),
    )

    first = cli("k8s", "tunnel", "start", "--port", str(listener.port))
    second = cli("k8s", "tunnel", "start", "--port", str(listener.port))

    login, forward = process_fake.calls[0], process_fake.calls[1]
    record = load_tunnel(tunnel_state_file())
    assert (
        first.exit_code,
        second.exit_code,
        login.argv[1:],
        login.capture_output,
        login.detached,
        forward.argv[1:],
        len(_forward_calls(process_fake)),
        (record.pid, record.hostname, record.port) if record else None,
    ) == (
        0,
        0,
        ("access", "login", "--quiet", f"https://{_HOST}"),
        False,
        False,
        (
            "access",
            "tcp",
            "--hostname",
            _HOST,
            "--url",
            f"{DEFAULT_REST_HOST}:{listener.port}",
            "--logfile",
            str(tunnel_state_file().with_suffix(".log")),
        ),
        1,
        (forward_child.pid, _HOST, listener.port),
    )


def test_start_with_context_adds_the_tunnel_context(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    process_fake: ProcessFake,
    listener: _Listener,
) -> None:
    """`--context` writes the `<cluster>-tunnel` cluster and context from the home context."""
    config(k8s={"tunnel_host": _HOST, "context": "home"})
    forward_child = RunningForward()
    process_fake.answer(
        lambda call: _is_tcp_forward(call.argv),
        ProcessAnswer(process=listener.opened_by(forward_child)),
    )
    process_fake.answer(
        ("kubectl", "config", "view"), ProcessAnswer(stdout="home-cluster\nadmin\nQ0EtREFUQQ==")
    )

    result = cli("k8s", "tunnel", "start", "--port", str(listener.port), "--context")

    kubectl = [call.argv for call in process_fake.calls if call.argv[0] == "kubectl"]
    record = load_tunnel(tunnel_state_file())
    assert (result.exit_code, kubectl[1:], record.context if record else None) == (
        0,
        [
            (
                "kubectl",
                "config",
                "set-cluster",
                "home-cluster-tunnel",
                f"--server=https://{DEFAULT_REST_HOST}:{listener.port}",
                "--tls-server-name=kubernetes.default.svc",
            ),
            (
                "kubectl",
                "config",
                "set",
                "clusters.home-cluster-tunnel.certificate-authority-data",
                "Q0EtREFUQQ==",
            ),
            (
                "kubectl",
                "config",
                "set-context",
                "home-cluster-tunnel",
                "--cluster=home-cluster-tunnel",
                "--user=admin",
            ),
        ],
        "home-cluster-tunnel",
    )


def test_start_dry_run_starts_nothing(
    cli: Callable[..., Any], config: Callable[..., Path], process_fake: ProcessFake
) -> None:
    """A dry run prints the login and the forward and starts no process."""
    config(k8s={"tunnel_host": _HOST})

    result = cli("k8s", "tunnel", "start", "--dry-run")

    assert (
        result.exit_code,
        process_fake.calls,
        "access login" in result.output,
        "access tcp" in result.output,
        tunnel_state_file().exists(),
    ) == (0, [], True, True, False)


def test_stop_ends_the_forward_process_group(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    process_fake: ProcessFake,
    listener: _Listener,
) -> None:
    """Stop signals the recorded forward's group and removes the record."""
    config(k8s={"tunnel_host": _HOST})
    forward_child = RunningForward()
    process_fake.answer(
        lambda call: _is_tcp_forward(call.argv),
        ProcessAnswer(process=listener.opened_by(forward_child)),
    )
    cli("k8s", "tunnel", "start", "--port", str(listener.port))

    result = cli("k8s", "tunnel", "stop")

    assert (
        result.exit_code,
        forward_child.signals,
        process_fake.terminated_pids,
        load_tunnel(tunnel_state_file()),
    ) == (0, [signal.SIGTERM], [(forward_child.pid, signal.SIGTERM)], None)


def test_status_counts_a_refused_credential_as_an_answer(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    listener: _Listener,
) -> None:
    """A 401 from `/version` tells that the tunnel reached the API server."""
    config(k8s={"tunnel_host": _HOST, "context": FAKE_CONTEXT})
    fake = FakeCluster(contexts=(FAKE_CONTEXT, "home-tunnel"), version=_RefusingVersion())
    KubernetesService.install(fake)
    listener.open()

    result = cli(
        "k8s", "tunnel", "status", "--port", str(listener.port), "--context", "home-tunnel"
    )

    assert (
        result.exit_code,
        "listening" in result.output,
        "answers" in result.output,
        fake.connects[-1],
    ) == (0, True, True, "home-tunnel")


def test_status_with_nothing_recorded_or_listening(
    cli: Callable[..., Any], config: Callable[..., Path], refusing_port: int
) -> None:
    """With no forward and a closed port, status says so and checks no API server."""
    config(k8s={"tunnel_host": _HOST})

    result = cli("k8s", "tunnel", "status", "--port", str(refusing_port))

    assert (
        result.exit_code,
        "No tunnel forward" in result.output,
        "not listening" in result.output,
    ) == (
        0,
        True,
        True,
    )


@pytest.mark.parametrize(
    ("version", "unreachable", "answers"),
    [
        (FakeVersion(), False, True),
        (_RefusingVersion(), False, True),
        (FakeVersion(), True, False),
    ],
    ids=["200", "401", "refused"],
)
def test_api_server_answers_counts_any_http_status(
    cluster: FakeCluster, version: FakeVersion, unreachable: bool, answers: bool
) -> None:
    """Any HTTP status from `/version` is an answer; a refused connection is not."""
    cluster.version = version
    if unreachable:
        cluster.unreachable()

    assert KubernetesService.get_instance().api_server_answers(FAKE_CONTEXT) is answers


def test_a_record_counts_only_while_its_process_runs(process_fake: ProcessFake) -> None:
    """A recorded pid counts as the forward only while it keeps its start time."""
    forward_child = process_fake.issue_child(RunningForward())
    record = TunnelRecord(
        pid=forward_child.pid,
        start_ticks=process_fake.process_start_ticks(forward_child.pid),
        hostname=_HOST,
        address=DEFAULT_REST_HOST,
        port=16443,
        log_file="tunnel.log",
    )
    running = record.is_alive
    forward_child.kill()

    assert (running, record.is_alive) == (True, False)


def test_start_gives_up_when_the_port_never_listens_after_the_timeout_on_the_clock_seam(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    process_fake: ProcessFake,
    tcp_probe: TcpProbe,
    clock: ClockFake,
) -> None:
    """A port that never listens ends the start at the timeout of the clock seam: it waits 15 s in
    steps of 0.2 s, stops the forward and forgets its record."""
    config(k8s={"tunnel_host": _HOST})
    forward_child = RunningForward()
    process_fake.answer(
        lambda call: _is_tcp_forward(call.argv), ProcessAnswer(process=forward_child)
    )

    result = cli("k8s", "tunnel", "start", "--port", "45123")

    assert (
        result.exit_code != 0,
        set(clock.waits),
        15.0 <= sum(clock.waits) < 15.5,
        process_fake.terminated_pids,
        tunnel_state_file().exists(),
    ) == (True, {0.2}, True, [(forward_child.pid, signal.SIGTERM)], False)
