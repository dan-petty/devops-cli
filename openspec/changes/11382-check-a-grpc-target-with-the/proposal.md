# Proposal

## Why

`devops sandbox probe --protocol grpc` opens a TCP connection only and reports `PASS` with "gRPC listener active" (`probe_grpc`, `src/devops_cli/sandbox/probe.py:310-331`). A server that speaks no gRPC passes, and the `service` argument only changes the message. The probe must call the gRPC health protocol so an open port is not reported as a healthy gRPC service (#11382, part 4 of 8 of #11311).

## What Changes

- `probe_grpc` calls `grpc.health.v1.Health/Check` with the requested service name. An empty service name asks for the health of the whole server. As `probe_tcp` does, it resolves and vets the target one time at the private egress level and dials each admitted IP address in turn, each for at most the probe timeout. It takes no proxy from the environment, and it sends the target as the authority of the request.
- The gRPC check reports `PASS` only for `SERVING`. It reports `FAIL` for `NOT_SERVING`, a listener that answers with something other than gRPC, a missing health service (`UNIMPLEMENTED`), an unknown service name (`NOT_FOUND`), a refused address and each other gRPC error. It reports `TIMEOUT` when the server does not answer in time; an open port that stays silent gives this status. Each message names the requested service when one is given.
- `devops sandbox probe` gets `--service <name>`, with an empty default. The command passes the name through `WorkloadSandboxEngine.probe` and `run_sandbox_probes` to `probe_grpc`.
- The result table prints a message as text. An error text of a server can hold brackets, which Rich reads as markup: `dial [/run/db.sock] refused` stops the command before it prints a result.
- `grpcio==1.86.1` and `grpcio-health-checking==1.86.1` become direct dependencies, with the stubs `types-grpcio==1.86.1.20261217` and `types-grpcio-health-checking==1.86.0.20261217` in the dev group. `uv.lock` and the deptry package-module map stay in step.
- Tests start local gRPC health servers, a gRPC server without the health service, an HTTP listener and a silent listener. The existing test that expects a pass of a raw socket goes away.
- `SECURITY.md` rule 2 names the gRPC check, because it dials with gRPC and not with an httpx2 client.
- The option, the messages and the exit statuses can be seen by a user, so the change has a spec delta for the new capability `sandbox-probe`.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `sandbox-probe`: what the gRPC check of `devops sandbox probe` calls, what it reports for each health status and error, and how the `--service` option carries a service name.

### Modified Capabilities

None.

## Impact

- Code: new `src/devops_cli/sandbox/grpc_health.py`, `src/devops_cli/sandbox/probe.py`, `src/devops_cli/sandbox/engine.py`, `src/devops_cli/commands/sandbox.py`, `src/devops_cli/lang/en/help.py`.
- Dependencies and configuration: `pyproject.toml`, `uv.lock`.
- Tests: `tests/sandbox/test_sandbox_probe.py`.
- Documents: `SECURITY.md` and the generated `docs/commands/sandbox.md`. `docs/CLI_REFERENCE.md` lists no options, so it does not change.
- Specs: the new `sandbox-probe` (`specs/sandbox-probe/spec.md` of this change).

## Feasibility

**Premise verdict:** holds

The tree at branch base `15e1ed99d` (`pyproject.toml` version `0.424.5`) holds the defect as the issue states it:

- `src/devops_cli/sandbox/probe.py:310-331`: `probe_grpc` calls only `probe_tcp`; when TCP passes it returns `PASS` with `gRPC listener active`, and `service` appears only in that message. `src/devops_cli/sandbox/probe.py:500` calls `probe_grpc(host, port, timeout=timeout)` with no service.
- `src/devops_cli/commands/sandbox.py:418-499`: `probe` has no `--service` option. `uv run devops sandbox probe --help` prints no `--service` line.
- A local HTTP server probed with `uv run python -c ...` gave `pass gRPC listener active on 127.0.0.1:37473 for service 'checkout'`, so a non-gRPC listener passes today.
- `tests/sandbox/test_sandbox_probe.py:260-273`: `test_probe_grpc_reachability` starts a raw socket listener and accepts `PASS` or `SKIPPED`. `uv run pytest -n 0 tests/sandbox/test_sandbox_probe.py -k grpc -q` passed 3 tests, proving the current suite accepts the TCP-only behavior.
- `uv run python -c "import grpc_health"` failed with `ModuleNotFoundError`. `uv.lock:1438-1439` holds `grpcio` 1.86.0 only as a dependency of `qdrant-client` (`uv.lock:3526-3538`).
- PyPI metadata for `grpcio-health-checking` 1.86.1 gives `License-Expression: Apache-2.0`, `Requires-Dist: protobuf<8.0.0,>=7.35.1` and `grpcio>=1.86.1`, and `grpcio` 1.86.1 publishes cp315 wheels. A local probe with those versions returned `UNIMPLEMENTED` for a gRPC server with no health servicer, `NOT_FOUND` for an unknown service, and `UNAVAILABLE ... Failed parsing HTTP/2` for an HTTP/1 listener.
- With those packages installed in a temporary Python 3.15 environment, `mypy --strict` failed on `import grpc` and `import grpc_health.v1` with `import-untyped`; adding `types-grpcio` 1.86.1.20261217 and `types-grpcio-health-checking` 1.86.0.20261217 made the strict check pass.

## Existing Tool Considered

Use `grpcio-health-checking` 1.86.1 (Apache-2.0, maintained by the gRPC authors, cp315 support) with `grpcio` 1.86.1. Its wheel holds `grpc_health/v1/health_pb2_grpc.py:class HealthStub` with the `/grpc.health.v1.Health/Check` call, `grpc_health/v1/health_pb2.pyi:HealthCheckResponse.ServingStatus` with `SERVING` and `NOT_SERVING`, and `grpc_health/v1/health.py:class HealthServicer` for local test servers. The alternatives check in #11382 records this package as in use.

Internal code deleted: the TCP-only success path in `probe_grpc` (`src/devops_cli/sandbox/probe.py:311-331`) and the raw-socket `test_probe_grpc_reachability` (`tests/sandbox/test_sandbox_probe.py:260-273`). A custom gRPC client would need an HTTP/2 client, protobuf messages and a test servicer, so the maintained package is the cheaper path.
