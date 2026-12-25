"""Submodule-aligned test suite for sandbox endpoint readiness and health probing subsystem."""

from __future__ import annotations

import json
import socket
import threading
import typing
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, ClassVar
from unittest.mock import MagicMock, patch

import grpc
import pytest
from grpc_health.v1 import health, health_pb2, health_pb2_grpc

from devops_cli.exceptions import ValidationError
from devops_cli.exceptions.sandbox import SandboxNotFoundError
from devops_cli.sandbox.engine import WorkloadSandboxEngine
from devops_cli.sandbox.models import (
    EndpointProbeResult,
    PortBinding,
    ProbeProtocol,
    ProbeStatus,
    SandboxInstance,
    SandboxProbeReport,
    SandboxStatus,
)
from devops_cli.sandbox.probe import (
    probe_grpc,
    probe_http,
    probe_openapi,
    probe_tcp,
    run_sandbox_probes,
)
from devops_cli.telemetry import ContextPropagatingThreadPoolExecutor
from tests.support.fakes.dns import DnsFake
from tests.support.waits import POLL_INTERVAL_SECONDS, THREAD_HANDOFF_BOUND_SECONDS

# ─────────────────────────────────────────────────────────────────────────────
# 1. Models Serialization Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_probe_models_serialization() -> None:
    """Test serialization and deserialization of probe models."""
    result = EndpointProbeResult(
        protocol=ProbeProtocol.HTTP,
        target="http://127.0.0.1:8080/healthz",
        status=ProbeStatus.PASS,
        latency_ms=12.4,
        status_code=200,
        message="HTTP 200 OK",
        details={"path": "/healthz"},
        timestamp="2026-09-12T12:00:00Z",
    )
    dumped = result.model_dump()
    assert dumped["protocol"] == "http"
    assert dumped["status"] == "pass"
    assert dumped["latency_ms"] == 12.4
    assert dumped["status_code"] == 200

    report = SandboxProbeReport(
        instance_id="sandbox-test-107",
        target="127.0.0.1:8080",
        overall_status=ProbeStatus.PASS,
        total_probes=1,
        passed_probes=1,
        failed_probes=0,
        duration_seconds=0.015,
        results=[result],
        created_at="2026-09-12T12:00:00Z",
    )
    report_dump = report.model_dump()
    assert report_dump["instance_id"] == "sandbox-test-107"
    assert report_dump["overall_status"] == "pass"
    assert len(report_dump["results"]) == 1


# ─────────────────────────────────────────────────────────────────────────────
# 2. TCP Probing Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_probe_tcp_success() -> None:
    """Test TCP socket probe against an active local listener."""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    host, port = server.getsockname()

    try:
        res = probe_tcp(host, port, timeout=2.0)
        assert res.protocol == ProbeProtocol.TCP
        assert res.status == ProbeStatus.PASS
        assert res.latency_ms > 0
        assert f"{host}:{port}" in res.target
    finally:
        server.close()


def test_probe_tcp_connection_refused(refusing_port: int) -> None:
    """Test TCP probe against a port that refuses connections."""
    res = probe_tcp("127.0.0.1", refusing_port, timeout=1.0)
    assert res.protocol == ProbeProtocol.TCP
    assert res.status == ProbeStatus.FAIL
    assert res.message is not None
    assert len(res.message) <= 256


def test_probe_tcp_timeout() -> None:
    """Test TCP probe timeout handling."""
    with patch("socket.socket") as mock_sock_cls:
        mock_sock = MagicMock()
        mock_sock.connect.side_effect = TimeoutError("timed out")
        mock_sock_cls.return_value = mock_sock

        res = probe_tcp("127.0.0.1", 9999, timeout=0.1)
        assert res.status == ProbeStatus.TIMEOUT
        assert "timeout" in (res.message or "").lower()


# ─────────────────────────────────────────────────────────────────────────────
# 3. HTTP Probing Tests
# ─────────────────────────────────────────────────────────────────────────────


class _MockHTTPHandler(BaseHTTPRequestHandler):
    request_headers: ClassVar[list[dict[str, str]]] = []

    def do_GET(self) -> None:
        self.request_headers.append(dict(self.headers))
        if self.path in ("/healthz", "/health", "/ready"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok","service":"catalog"}')
        elif self.path == "/error":
            self.send_response(500)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Internal Server Error")
        elif self.path == "/openapi.json":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            schema = {
                "openapi": "3.0.0",
                "info": {"title": "Test API", "version": "1.0.0"},
                "paths": {
                    "/healthz": {"get": {"summary": "Health check"}},
                    "/version": {"get": {"summary": "Version check"}},
                },
            }
            self.wfile.write(json.dumps(schema).encode("utf-8"))
        elif self.path == "/version":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"version":"1.0.0"}')
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        pass  # suppress logging during test execution


@pytest.fixture
def http_server() -> Generator[str]:
    """Spin up an ephemeral local HTTP test server."""
    _MockHTTPHandler.request_headers.clear()
    server = HTTPServer(("127.0.0.1", 0), _MockHTTPHandler)
    host = str(server.server_address[0])
    port = int(server.server_address[1])
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": POLL_INTERVAL_SECONDS}, daemon=True
    )
    thread.start()
    yield f"http://{host}:{port}"
    server.shutdown()
    server.server_close()


def test_probe_http_success(http_server: str) -> None:
    """Test HTTP probe with matching status code and regex assertion."""
    url = f"{http_server}/healthz"
    res = probe_http(url, expected_statuses=[200], regex=r'"status":\s*"ok"', timeout=2.0)
    assert res.protocol == ProbeProtocol.HTTP
    assert res.status == ProbeStatus.PASS
    assert res.status_code == 200
    assert res.latency_ms > 0


def test_probe_http_status_mismatch(http_server: str) -> None:
    """Test HTTP probe when server returns unexpected error code."""
    url = f"{http_server}/error"
    res = probe_http(url, expected_statuses=[200], timeout=2.0)
    assert res.protocol == ProbeProtocol.HTTP
    assert res.status == ProbeStatus.FAIL
    assert res.status_code == 500
    assert "status" in (res.message or "").lower()


def test_probe_http_regex_mismatch(http_server: str) -> None:
    """Test HTTP probe when response body does not match regex."""
    url = f"{http_server}/healthz"
    res = probe_http(url, expected_statuses=[200], regex=r'"status":\s*"unhealthy"', timeout=2.0)
    assert res.protocol == ProbeProtocol.HTTP
    assert res.status == ProbeStatus.FAIL
    assert "regex" in (res.message or "").lower()


def test_probe_http_latency_sla_exceeded(http_server: str) -> None:
    """Test HTTP probe failing SLA when latency budget is exceeded."""
    url = f"{http_server}/healthz"
    res = probe_http(url, latency_budget_ms=0.0001, timeout=2.0)
    assert res.protocol == ProbeProtocol.HTTP
    assert res.status == ProbeStatus.FAIL
    assert "sla" in (res.message or "").lower()


def test_probe_http_unreachable(refusing_port: int) -> None:
    """Test HTTP probe against unreachable server."""
    res = probe_http(f"http://127.0.0.1:{refusing_port}/healthz", timeout=1.0)
    assert res.protocol == ProbeProtocol.HTTP
    assert res.status == ProbeStatus.FAIL
    assert res.message is not None


# ─────────────────────────────────────────────────────────────────────────────
# 4. OpenAPI Probing Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_probe_openapi_schema_success(http_server: str) -> None:
    """Test OpenAPI schema crawler discovering and executing safe GET probes."""
    results = probe_openapi(http_server, schema_path="/openapi.json", timeout=2.0)
    assert len(results) >= 2  # schema probe itself + /healthz + /version
    # Verify the schema was retrieved successfully
    schema_res = results[0]
    assert schema_res.protocol == ProbeProtocol.OPENAPI
    assert schema_res.status == ProbeStatus.PASS
    # Verify discovered endpoints
    discovered_paths = [r.details.get("path") for r in results if "path" in r.details]
    assert "/healthz" in discovered_paths or "/version" in discovered_paths


def test_probe_openapi_missing(http_server: str) -> None:
    """Test OpenAPI crawler against missing schema."""
    results = probe_openapi(http_server, schema_path="/nonexistent.json", timeout=2.0)
    assert len(results) == 1
    assert results[0].protocol == ProbeProtocol.OPENAPI
    assert results[0].status == ProbeStatus.FAIL


# ─────────────────────────────────────────────────────────────────────────────
# 5. gRPC Probing Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_probe_grpc_unreachable(refusing_port: int) -> None:
    """Test gRPC probe on unreachable host:port."""
    res = probe_grpc("127.0.0.1", refusing_port, timeout=1.0)
    assert res.protocol == ProbeProtocol.GRPC
    assert res.status == ProbeStatus.FAIL


class _RecordingHealth(health.HealthServicer):
    """A health servicer that records the service name and the time that remains of each request."""

    def __init__(self) -> None:
        super().__init__()
        self.requests: list[str] = []
        self.limits: list[float] = []

    @typing.override
    def Check(self, request: Any, context: Any) -> Any:
        self.requests.append(str(request.service))
        self.limits.append(context.time_remaining())
        return super().Check(request, context)


class _AbortingHealth(health.HealthServicer):
    """A health servicer that ends each call with INTERNAL and a text in brackets."""

    @typing.override
    def Check(self, request: Any, context: Any) -> Any:
        context.abort(grpc.StatusCode.INTERNAL, "[/run/db] refused")


@contextmanager
def _grpc_server(servicer: health.HealthServicer | None) -> Iterator[int]:
    """Run a gRPC server on `127.0.0.1:0` and yield its port; with None it serves no health service."""
    server = grpc.server(ContextPropagatingThreadPoolExecutor(max_workers=2))
    if servicer is not None:
        health_pb2_grpc.add_HealthServicer_to_server(servicer, server)
    port = int(server.add_insecure_port("127.0.0.1:0"))
    server.start()
    try:
        yield port
    finally:
        server.stop(grace=None)


@contextmanager
def _silent_listener(address: str, port: int = 0) -> Iterator[int]:
    """Listen on a TCP port and never accept, so a client connects and gets no answer."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind((address, port))
        listener.listen(1)
        yield int(listener.getsockname()[1])


def _serve_one_http2_connection(listener: socket.socket, received: list[bytes]) -> None:
    """Accept one connection, send the empty SETTINGS frame and keep what the client sends."""
    try:
        connection, _ = listener.accept()
    except OSError:
        return
    with connection:
        connection.sendall(bytes([0, 0, 0, 4, 0, 0, 0, 0, 0]))
        try:
            while chunk := connection.recv(4096):
                received.append(chunk)
        except OSError:
            return


@pytest.fixture
def health_server() -> Iterator[tuple[int, _RecordingHealth]]:
    """The port and the servicer of a health server: `checkout` serves, `stopped` does not, the
    status of `starting` is not known, and `newer` has a status that this release does not name."""
    servicer = _RecordingHealth()
    servicer.set("checkout", health_pb2.HealthCheckResponse.SERVING)
    servicer.set("stopped", health_pb2.HealthCheckResponse.NOT_SERVING)
    servicer.set("starting", health_pb2.HealthCheckResponse.UNKNOWN)
    servicer.set("newer", 99)
    with _grpc_server(servicer) as port:
        yield port, servicer


@pytest.mark.parametrize(
    ("service", "status", "text", "grpc_status"),
    [
        ("checkout", ProbeStatus.PASS, "SERVING", "SERVING"),
        ("", ProbeStatus.PASS, "SERVING", "SERVING"),
        ("stopped", ProbeStatus.FAIL, "NOT_SERVING", "NOT_SERVING"),
        ("starting", ProbeStatus.FAIL, "UNKNOWN", "UNKNOWN"),
        ("newer", ProbeStatus.FAIL, "99", "99"),
        ("absent", ProbeStatus.FAIL, "the health service does not know the service", "NOT_FOUND"),
    ],
)
def test_the_grpc_probe_reports_the_health_status_of_the_service(
    health_server: tuple[int, _RecordingHealth],
    service: str,
    status: ProbeStatus,
    text: str,
    grpc_status: str,
) -> None:
    """The probe passes only for SERVING, names the service and sends the name in the request."""
    port, servicer = health_server
    subject = f"gRPC service '{service}'" if service else "gRPC server"

    res = probe_grpc("127.0.0.1", port, service=service, timeout=2.0)

    assert (res.protocol, res.status, res.message) == (
        ProbeProtocol.GRPC,
        status,
        f"{subject} on 127.0.0.1:{port}: {text}",
    )
    assert (servicer.requests, res.details["grpc_status"]) == ([service], grpc_status)


def test_the_grpc_probe_fails_when_the_server_has_no_health_service() -> None:
    """A gRPC server that implements no `grpc.health.v1.Health` fails and says so."""
    with _grpc_server(None) as port:
        res = probe_grpc("127.0.0.1", port, timeout=2.0)

    assert (res.status, res.message) == (
        ProbeStatus.FAIL,
        f"gRPC server on 127.0.0.1:{port}: the health service is not available",
    )


def test_the_grpc_probe_fails_for_an_open_port_that_speaks_http(http_server: str) -> None:
    """An open TCP port with no gRPC server fails: before this change it gave PASS."""
    host, _, port = http_server.removeprefix("http://").rpartition(":")

    res = probe_grpc(host, int(port), timeout=2.0)

    assert res.status == ProbeStatus.FAIL
    assert res.details["grpc_status"] == "UNAVAILABLE"


def test_the_grpc_probe_times_out_for_a_silent_listener() -> None:
    """A listener that accepts the connection and never answers gives TIMEOUT."""
    with _silent_listener("127.0.0.1") as port:
        (res,) = run_sandbox_probes(
            f"127.0.0.1:{port}", protocols=[ProbeProtocol.GRPC], timeout=0.2
        ).results

    assert (res.status, res.message) == (
        ProbeStatus.TIMEOUT,
        f"gRPC server on 127.0.0.1:{port}: no answer after 0.2s",
    )


def test_the_grpc_probe_sends_the_timeout_of_the_command(
    health_server: tuple[int, _RecordingHealth],
) -> None:
    """The request carries the timeout as its deadline. The time that remains only falls, so a
    slow host cannot put it above the timeout."""
    port, servicer = health_server

    run_sandbox_probes(f"127.0.0.1:{port}", protocols=[ProbeProtocol.GRPC], timeout=2.0)

    assert [limit <= 2.1 for limit in servicer.limits] == [True]


def test_the_grpc_probe_dials_each_vetted_address_and_takes_no_proxy(
    dns: DnsFake, monkeypatch: pytest.MonkeyPatch, refusing_port: int
) -> None:
    """The probe resolves the host once, dials each admitted address and ignores each proxy."""
    servicer = _RecordingHealth()
    with _grpc_server(servicer) as port, _silent_listener("127.0.0.2", port):
        dns.script("svc.example.com", ["127.0.0.3", "127.0.0.2", "127.0.0.1"], ["192.0.2.1"])
        proxy = f"http://127.0.0.1:{refusing_port}"
        for name in ("grpc_proxy", "https_proxy", "http_proxy"):
            monkeypatch.setenv(name, proxy)
        monkeypatch.setenv("GRPC_ADDRESS_HTTP_PROXY", f"127.0.0.1:{refusing_port}")
        monkeypatch.setenv("GRPC_ADDRESS_HTTP_PROXY_ENABLED_ADDRESSES", "127.0.0.0/8")

        res = probe_grpc("svc.example.com", port, timeout=0.5)

    assert (res.status, len(dns.lookups_of("svc.example.com")), servicer.requests) == (
        ProbeStatus.PASS,
        1,
        [""],
    )


def test_the_grpc_probe_stops_at_the_first_answer(
    dns: DnsFake, health_server: tuple[int, _RecordingHealth]
) -> None:
    """An answer of the server ends the loop over the addresses, also when it is NOT_SERVING."""
    port, servicer = health_server
    dns.add("svc.example.com", "127.0.0.1", "127.0.0.3")

    res = probe_grpc("svc.example.com", port, service="stopped", timeout=0.5)

    assert (res.status, res.message, servicer.requests) == (
        ProbeStatus.FAIL,
        f"gRPC service 'stopped' on svc.example.com:{port}: NOT_SERVING",
        ["stopped"],
    )


@pytest.mark.parametrize(
    ("host", "authority"),
    [
        ("svc.example.com", "svc.example.com"),
        ("m\u00fcnchen.example", "xn--mnchen-3ya.example"),
    ],
)
def test_the_grpc_probe_names_the_target_as_the_authority(
    dns: DnsFake, host: str, authority: str
) -> None:
    """A server that routes by host name sees the target in the authority of the request, and an
    IDN host as its A-label: HTTP/2 permits only ASCII there."""
    dns.add(host, "127.0.0.1")
    received: list[bytes] = []
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(THREAD_HANDOFF_BOUND_SECONDS)
        port = int(listener.getsockname()[1])
        thread = threading.Thread(
            target=_serve_one_http2_connection, args=(listener, received), daemon=True
        )
        thread.start()
        probe_grpc(host, port, timeout=1.0)
        thread.join(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    assert f"{authority}:{port}".encode() in b"".join(received)


def test_the_grpc_probe_refuses_a_cloud_metadata_target(dns: DnsFake) -> None:
    """A metadata name and a name that answers a metadata address fail, with no dial."""
    dns.script("example.com", ["169.254.169.254"])
    results = [
        probe_grpc("metadata.google.internal", 80, timeout=1.0),
        probe_grpc("example.com", 80, timeout=1.0),
    ]

    assert [(res.status, "cloud metadata" in (res.message or "")) for res in results] == [
        (ProbeStatus.FAIL, True),
        (ProbeStatus.FAIL, True),
    ]


def test_the_grpc_probe_fails_when_the_lookup_finds_no_address(dns: DnsFake) -> None:
    """A name that no lookup finds fails with the lookup error."""
    res = probe_grpc("absent.example.com", 50051, timeout=1.0)

    assert res.status == ProbeStatus.FAIL
    assert (res.message or "").startswith(
        "gRPC server on absent.example.com:50051: the lookup of the host failed: "
    )


# ─────────────────────────────────────────────────────────────────────────────
# 6. High-Level Orchestrator Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_run_sandbox_probes_with_instance(http_server: str, tmp_path: Path) -> None:
    """Test run_sandbox_probes against a SandboxInstance object."""
    port = int(http_server.split(":")[-1])
    instance = SandboxInstance(
        instance_id="sandbox-test-instance-1",
        container_id="cont-123456",
        name="web-svc",
        image="python:3.14-slim",
        status=SandboxStatus.RUNNING,
        port_bindings=[PortBinding(container_port=80, host_port=port, protocol="tcp")],
        workspace_dir=str(tmp_path / "workspace"),
        created_at="2026-09-12T12:00:00Z",
        uptime_seconds=60.0,
    )

    report = run_sandbox_probes(
        instance,
        protocols=[ProbeProtocol.TCP, ProbeProtocol.HTTP],
        http_paths=["/healthz"],
        timeout=2.0,
    )
    assert report.instance_id == "sandbox-test-instance-1"
    assert report.overall_status == ProbeStatus.PASS
    assert report.total_probes >= 2
    assert report.passed_probes >= 2
    assert report.failed_probes == 0


def test_run_sandbox_probes_with_raw_url(http_server: str) -> None:
    """Test run_sandbox_probes against raw host:port or URL string."""
    report = run_sandbox_probes(
        http_server,
        protocols=[ProbeProtocol.HTTP],
        http_paths=["/healthz"],
        timeout=2.0,
    )
    assert report.overall_status == ProbeStatus.PASS
    assert report.passed_probes >= 1


# ─────────────────────────────────────────────────────────────────────────────
# 7. CLI Command Tests (`devops sandbox probe`)
# ─────────────────────────────────────────────────────────────────────────────


def test_cli_sandbox_probe_dry_run(cli: Callable[..., Any]) -> None:
    """Test sandbox probe in dry-run mode."""
    result = cli("sandbox", "probe", "sandbox-123", "--dry-run")
    assert result.exit_code == 0
    assert "dry-run" in result.output.lower() or "probe" in result.output.lower()


def test_cli_sandbox_probe_by_instance_id_success(
    cli: Callable[..., Any], register_sandbox: Callable[..., SandboxInstance], http_server: str
) -> None:
    """Test sandbox probe CLI command against existing sandbox instance."""
    register_sandbox("sandbox-test-123", host_ports=[int(http_server.split(":")[-1])])

    result = cli("sandbox", "probe", "sandbox-test-123", "-p", "tcp,http", "--path", "/healthz")

    assert result.exit_code == 0
    assert "PASS" in result.output
    assert "/healthz" in result.output


def test_cli_sandbox_probe_json_output(
    cli: Callable[..., Any], register_sandbox: Callable[..., SandboxInstance], http_server: str
) -> None:
    """Test sandbox probe CLI command with JSON output format."""
    port = int(http_server.split(":")[-1])
    register_sandbox("sandbox-json-123", host_ports=[port])

    result = cli("sandbox", "probe", "sandbox-json-123", "-p", "tcp", "--json")

    assert result.exit_code == 0
    parsed = json.loads(result.output)
    assert (parsed["instance_id"], parsed["overall_status"]) == ("sandbox-json-123", "pass")
    assert [(r["protocol"], r["target"]) for r in parsed["results"]] == [
        ("tcp", f"127.0.0.1:{port}")
    ]


def test_cli_sandbox_probe_instance_not_found(cli: Callable[..., Any], docker_daemon: Any) -> None:
    """Test sandbox probe with non-existent instance identifier."""
    result = cli("sandbox", "probe", "nonexistent-instance")

    assert result.exit_code != 0
    assert "not found" in result.output.lower()


@pytest.mark.parametrize("service", ["checkout", ""])
@pytest.mark.parametrize("target_kind", ["instance", "address"])
def test_cli_sandbox_probe_grpc_passes_the_service_name(
    cli: Callable[..., Any],
    register_sandbox: Callable[..., SandboxInstance],
    health_server: tuple[int, _RecordingHealth],
    target_kind: str,
    service: str,
) -> None:
    """`--service` reaches the health request, for a registered sandbox and for a raw address."""
    port, servicer = health_server
    register_sandbox("sandbox-grpc-1", host_ports=[port])
    target = "sandbox-grpc-1" if target_kind == "instance" else f"127.0.0.1:{port}"
    args = ["sandbox", "probe", target, "--protocol", "grpc"]
    if service:
        args += ["--service", service]

    result = cli(*args)

    assert (result.exit_code, "PASS" in result.output, servicer.requests) == (0, True, [service])


def test_cli_sandbox_probe_grpc_prints_an_error_text_with_brackets(
    cli: Callable[..., Any],
) -> None:
    """A server error text in brackets is printed as text, and the command exits 1."""
    with _grpc_server(_AbortingHealth()) as port:
        result = cli("sandbox", "probe", f"127.0.0.1:{port}", "--protocol", "grpc")

    assert result.exit_code == 1
    assert "INTERNAL: [/run/db] refused" in " ".join(result.output.split())


def test_cli_sandbox_probe_grpc_prints_an_ipv6_target(cli: Callable[..., Any]) -> None:
    """A target with brackets is printed as text, in the title and in the target column."""
    result = cli("sandbox", "probe", "[fd00:ec2::254]:9", "--protocol", "grpc", "--timeout", "0.2")

    lines = [" ".join(line.split()) for line in result.output.splitlines()]
    assert "Probe Results: [fd00:ec2::254]:9" in lines
    assert [line for line in lines if line.split()[:2] == ["GRPC", "[fd00:ec2::254]:9"]]


def test_cli_sandbox_probe_help_names_the_service_option(cli: Callable[..., Any]) -> None:
    """The help of `devops sandbox probe` documents `--service`."""
    result = cli("sandbox", "probe", "--help")

    assert result.exit_code == 0
    assert "--service" in result.output


def test_engine_probe_reports_on_a_registered_instance(
    register_sandbox: Callable[..., SandboxInstance], http_server: str
) -> None:
    """The engine probes the published ports of a registered sandbox."""
    register_sandbox("sandbox-probe-unit-1", host_ports=[int(http_server.split(":")[-1])])

    report = WorkloadSandboxEngine().probe("sandbox-probe-unit-1", protocols=[ProbeProtocol.TCP])

    assert (report.instance_id, report.overall_status, report.total_probes) == (
        "sandbox-probe-unit-1",
        ProbeStatus.PASS,
        1,
    )


def test_engine_probe_raises_when_not_found() -> None:
    """Test WorkloadSandboxEngine.probe raises SandboxNotFoundError if not found."""
    with pytest.raises(SandboxNotFoundError) as raised:
        WorkloadSandboxEngine().probe("missing-id")
    assert raised.value.error_code == "SANDBOX_NOT_FOUND_ERROR"


@pytest.mark.parametrize(
    ("target", "probed_url"),
    [
        ("127.0.0.1:{port}", "http://127.0.0.1:{port}/x"),
        ("localhost:{port}", "http://localhost:{port}/x"),
        ("[::1]:{port}", "http://[::1]:{port}/x"),
        ("HTTPS://127.0.0.1:{port}", "https://127.0.0.1:{port}/x"),
    ],
)
def test_a_probe_target_names_its_scheme_host_and_port(
    refusing_port: int, target: str, probed_url: str
) -> None:
    """A target is a URL or host:port; without a scheme it is http."""
    report = run_sandbox_probes(
        target.format(port=refusing_port),
        protocols=[ProbeProtocol.HTTP],
        http_paths=["/x"],
        timeout=0.5,
    )

    assert [result.target for result in report.results] == [probed_url.format(port=refusing_port)]


@pytest.mark.parametrize("invalid_target", ["http://:8080", "example.com:abc"])
def test_a_probe_target_without_a_host_or_with_a_bad_port_is_refused(invalid_target: str) -> None:
    """A target that names no host, or a port that is no number, fails validation."""
    with pytest.raises(ValidationError) as exc_info:
        run_sandbox_probes(invalid_target, protocols=[ProbeProtocol.TCP])
    assert invalid_target in str(exc_info.value)


def test_run_sandbox_probes_with_openapi_and_grpc(refusing_port: int) -> None:
    """Test run_sandbox_probes with OPENAPI and GRPC protocols."""
    report = run_sandbox_probes(
        f"127.0.0.1:{refusing_port}",
        protocols=[ProbeProtocol.OPENAPI, ProbeProtocol.GRPC],
        timeout=1.0,
    )
    assert [result.protocol for result in report.results] == [
        ProbeProtocol.OPENAPI,
        ProbeProtocol.GRPC,
    ]


def test_probe_http_w3c_traceparent_propagation(http_server: str) -> None:
    """Verify probe_http automatically propagates W3C traceparent headers."""
    result = probe_http(f"{http_server}/health")

    sent = _MockHTTPHandler.request_headers[-1]
    assert result.status == ProbeStatus.PASS
    assert sent["traceparent"].startswith("00-")
    assert result.details.get("traceparent") == sent["traceparent"]
    assert "trace_id" in result.details


def test_run_sandbox_probes_generates_and_links_trace_id(http_server: str) -> None:
    """Verify run_sandbox_probes generates and correlates trace_id in report."""
    report = run_sandbox_probes(http_server, protocols=[ProbeProtocol.TCP])
    assert report.overall_status == ProbeStatus.PASS
    assert report.trace_id is not None
    assert len(report.trace_id) > 0


def test_probe_tcp_metadata_endpoint_blocked() -> None:
    """Verify probe_tcp refuses cloud metadata addresses and names, with no connect."""
    results = [probe_tcp("169.254.169.254", 80), probe_tcp("metadata.google.internal", 80)]

    assert [(result.status, "cloud metadata" in result.message) for result in results] == [
        (ProbeStatus.FAIL, True),
        (ProbeStatus.FAIL, True),
    ]


def test_probe_http_metadata_endpoint_blocked() -> None:
    """Verify probe_http refuses cloud metadata addresses and names, with no connect."""
    results = [
        probe_http("http://169.254.169.254/latest/meta-data"),
        probe_http("http://metadata.google.internal/computeMetadata/v1"),
    ]

    assert [(result.status, "cloud metadata" in result.message) for result in results] == [
        (ProbeStatus.FAIL, True),
        (ProbeStatus.FAIL, True),
    ]


@pytest.mark.parametrize(
    ("regex", "message"),
    [("a" * 300, "exceeds maximum length"), ("[unclosed-bracket", "Invalid regex")],
)
def test_probe_http_refuses_a_regex_that_is_too_long_or_not_valid(
    http_server: str, regex: str, message: str
) -> None:
    """Verify regex length limits and syntax error handling during HTTP response evaluation."""
    res = probe_http(f"{http_server}/health", expected_statuses=[200], regex=regex)

    assert res.status == ProbeStatus.FAIL
    assert message in (res.message or "")


def test_probe_tcp_metadata_trailing_dot_and_dns_blocked(dns: DnsFake) -> None:
    """Verify probe_tcp refuses a name that answers a metadata address, trailing dot or not.

    `169.254.169.254.` is a DNS name to glibc, not an address, so its answers are vetted like
    any other name's.
    """
    dns.script("169.254.169.254.", ["169.254.169.254"])
    dns.script("example.com", ["169.254.169.254"])
    results = [probe_tcp("169.254.169.254.", 80), probe_tcp("example.com", 80)]

    assert [(result.status, "cloud metadata" in result.message) for result in results] == [
        (ProbeStatus.FAIL, True),
        (ProbeStatus.FAIL, True),
    ]


def test_endpoint_probe_result_recursive_sanitizer() -> None:
    """Verify EndpointProbeResult recursively masks secrets and bounds oversized nested details."""
    raw_details = {
        "nested": {
            "token": "ghp_123456789012345678901234567890123456",
            "long_str": "x" * 2000,
        },
        "list_data": [
            "sk-ant-api03-12345678901234567890123456789012",
            {"key": "A" * 1500},
        ],
    }
    result = EndpointProbeResult(
        protocol=ProbeProtocol.HTTP,
        target="http://localhost:8080",
        status=ProbeStatus.PASS,
        details=raw_details,
    )
    assert "ghp_123456789012345678901234567890123456" not in result.details["nested"]["token"]
    assert "<masked-github-token>" in result.details["nested"]["token"]
    assert len(result.details["nested"]["long_str"]) <= 1024
    assert result.details["nested"]["long_str"].endswith("...")
    assert "<masked-anthropic-key>" in result.details["list_data"][0]
    assert len(result.details["list_data"][1]["key"]) <= 1024
    assert result.details["list_data"][1]["key"].endswith("...")


def test_probe_tcp_connects_to_vetted_sockaddr(dns: DnsFake) -> None:
    """Verify probe_tcp connects to the address it vetted, so a rebinding name cannot change it."""
    dns.script("example.com", ["127.0.0.1"], ["192.0.2.1"])
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        res = probe_tcp("example.com", listener.getsockname()[1], timeout=2.0)

    assert (res.status, len(dns.lookups_of("example.com"))) == (ProbeStatus.PASS, 1)


def test_probe_http_metadata_blocked(dns: DnsFake) -> None:
    """Verify probe_http refuses cloud metadata at the private level, by address or by answer."""
    literal = probe_http("http://169.254.169.254/latest/meta-data")
    dns.script("example.com", ["169.254.169.254"])
    answered = probe_http("http://example.com/computeMetadata/v1")

    assert [
        (result.status, "cloud metadata" in result.message) for result in (literal, answered)
    ] == [
        (ProbeStatus.FAIL, True),
        (ProbeStatus.FAIL, True),
    ]


def test_the_probe_timeout_bounds_every_connect(
    monkeypatch: pytest.MonkeyPatch, dns: DnsFake
) -> None:
    """`devops sandbox probe --timeout N` bounds each connect by N, for HTTP and OpenAPI as for TCP.

    An entry point client given a bare number reads it as the read timeout and keeps a 1 s connect, so a
    probe whose first SYN was dropped would report a timeout 'after N s' it never waited.
    """
    dns.answer_every_name()
    from tests.support.fakes.dial import http_response, record_connects
    from tests.support.fakes.dns import PUBLIC_ADDRESS

    schema = json.dumps({"paths": {"/healthz": {"get": {}}}})
    recorder = record_connects(
        monkeypatch,
        [http_response(200, schema), http_response(200, schema), http_response(200, "ok")],
    )

    results = probe_openapi("http://example.com", timeout=7.0)
    tcp = probe_tcp("example.com", 80, timeout=7.0)

    assert (
        [result.status for result in results],
        tcp.status,
        recorder.timeouts_of(PUBLIC_ADDRESS),
    ) == ([ProbeStatus.PASS, ProbeStatus.PASS], ProbeStatus.PASS, [7.0, 7.0, 7.0, 7.0])


def test_a_probe_status_is_stored_in_lower_case() -> None:
    """A probe report stores each status as the lower-case member name (#1538)."""
    assert [str(status) for status in ProbeStatus] == ["pass", "fail", "timeout", "skipped"]
