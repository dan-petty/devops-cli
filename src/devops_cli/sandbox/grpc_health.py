"""The gRPC health protocol call (`grpc.health.v1.Health/Check`) of the sandbox probe.

This module is imported at the call inside `probe_grpc`, never at the top of `probe.py`:
`devops_cli.sandbox/__init__.py` imports `probe.py`, and an import of `grpc` there would add
70 to 95 ms to each command that imports the package (#11382).
"""

from __future__ import annotations

import grpc
from grpc_health.v1 import health_pb2, health_pb2_grpc

from devops_cli.sandbox.models import ProbeStatus

# gRPC has two proxy settings and each channel option stops one of them. Without them, gRPC reads
# `http_proxy`, `https_proxy`, `grpc_proxy` or `GRPC_ADDRESS_HTTP_PROXY` and sends `CONNECT` to a
# proxy that the probe did not vet. Do not use `grpc.address_http_proxy` with an empty value: it
# also stops the proxy, but gRPC then prints an error line in each run.
_NO_PROXY: tuple[tuple[str, object], ...] = (
    ("grpc.enable_http_proxy", 0),
    ("grpc.address_http_proxy_enabled_addresses", ""),
)
# Each number of `HealthCheckResponse.ServingStatus` to its name. `ServingStatus.Name()` raises
# `ValueError` for a number that the client does not know, so the probe keeps its own map.
_STATUS_NAMES: dict[int, str] = {
    number: name for name, number in health_pb2.HealthCheckResponse.ServingStatus.items()
}


def _failed_call(
    code: grpc.StatusCode, details: str, timeout: float
) -> tuple[ProbeStatus, str, str]:
    """The probe status, the text and the gRPC status name of a failed `Health/Check` call."""
    if code == grpc.StatusCode.NOT_FOUND:
        return ProbeStatus.FAIL, "the health service does not know the service", code.name
    if code == grpc.StatusCode.UNIMPLEMENTED:
        return ProbeStatus.FAIL, "the health service is not available", code.name
    if code == grpc.StatusCode.DEADLINE_EXCEEDED:
        return ProbeStatus.TIMEOUT, f"no answer after {timeout}s", code.name
    return ProbeStatus.FAIL, f"{code.name}: {details}", code.name


def check_health(
    address: str, authority: str, service: str, timeout: float
) -> tuple[ProbeStatus, str, str]:
    """Call `Health/Check` on the gRPC server at `address` and give the probe status and text.

    `address` is an IP literal with its port, `authority` the target that the request names, and
    `service` the service to ask about; an empty name asks for the health of the whole server. The
    result is the probe status, the text of the message and the name of the gRPC status.
    """
    options = (*_NO_PROXY, ("grpc.default_authority", authority))
    request = health_pb2.HealthCheckRequest(service=service)
    with grpc.insecure_channel(address, options=options) as channel:
        try:
            response: health_pb2.HealthCheckResponse = health_pb2_grpc.HealthStub(channel).Check(
                request, timeout=timeout
            )
        except grpc.RpcError as exc:
            return _failed_call(exc.code(), exc.details() or "", timeout)
    name = _STATUS_NAMES.get(response.status, str(response.status))
    serving = response.status == health_pb2.HealthCheckResponse.SERVING
    return ProbeStatus.PASS if serving else ProbeStatus.FAIL, name, name
