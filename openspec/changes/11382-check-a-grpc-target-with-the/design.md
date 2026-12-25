# Design

## Context

See `proposal.md` for the defect. The state that shapes the approach:

- `probe_grpc` (`src/devops_cli/sandbox/probe.py:310-331`) calls `probe_tcp`, ignores the `service` argument in the request, and returns `PASS` with `gRPC listener active` for any open TCP port. Its caller `_dispatch_probes_for_port` (`:499-500`) passes no service, and `run_sandbox_probes` (`:376-410`) has no service parameter.
- The command `probe` (`src/devops_cli/commands/sandbox.py:418-499`) has no `--service` option. A registered sandbox goes through `WorkloadSandboxEngine.probe` (`src/devops_cli/sandbox/engine.py:536-563`); a raw `host:port` target calls `run_sandbox_probes` directly (`commands/sandbox.py:486-499`). Help text lives in `src/devops_cli/lang/en/help.py:3239-3244`.
- `probe_tcp` resolves the target once with `vet_addresses(host, port, EgressLevel.PRIVATE)` (`src/devops_cli/http/egress.py:195-210`) and dials the admitted IP literals. `SECURITY.md` rule 2 requires a client to resolve a host one time, at the connect, and dial only admitted addresses; cloud metadata addresses are refused at every level.
- `uv.lock:1438-1439` has `grpcio` 1.86.0 only through `qdrant-client` (`uv.lock:3526-3538`); `grpc_health` is not installed. `pyproject.toml:454-456` maps package names that differ from their import name for deptry.
- `tests/sandbox/test_sandbox_probe.py:260-273` asserts that a raw socket listener gives `PASS` or `SKIPPED`; this test encodes the defect and is replaced.

## Goals / Non-Goals

**Goals:**

- The gRPC check calls `grpc.health.v1.Health/Check` with the requested service and timeout, and reports `PASS` only for `SERVING`.
- A person can name the service with `devops sandbox probe --service <name>`, and the name reaches the request for both a registered sandbox and a raw target.
- Every failure the issue names has its own result status and message: `NOT_SERVING`, non-gRPC listener, missing health service, unknown service name, refused address and timeout.
- The probe preserves the existing resolve-once and private-egress rules.
- Direct dependencies, type-checking stubs, the lockfile, help text and generated command documents are current.
- The new tests fail on the tree before the change.

**Non-Goals:**

- No TLS or credential support for gRPC; `probe_grpc` keeps the plaintext channel it has today.
- No gRPC reflection, `Health/Watch` streaming, or a list of services.
- No change to TCP, HTTP or OpenAPI probes, to `plan_sandbox_probe` or to the dry-run plan shape.
- No change to `sandbox traces --probe`, which continues to use the default empty service.

## Decisions

### Package and typing setup

Add `grpcio==1.86.1` and `grpcio-health-checking==1.86.1` to `[project].dependencies`. `grpcio-health-checking` 1.86.1 requires `grpcio>=1.86.1` and `protobuf<8.0.0,>=7.35.1` (PyPI metadata); the lock already holds protobuf 7.37.0, so `uv lock` moves `grpcio` from 1.86.0 to 1.86.1 and adds the health package. The package is Apache-2.0 and publishes cp315 wheels.

Add `"grpcio" = "grpc"` and `"grpcio-health-checking" = "grpc_health"` to `[tool.deptry] package_module_name_map` (`pyproject.toml:455`), because deptry compares normalized package names with import names. Add `types-grpcio==1.86.1.20261217` and `types-grpcio-health-checking==1.86.0.20261217` to the `dev` dependency group. With those stubs, `mypy --strict` accepts `import grpc`, `from grpc_health.v1 import health_pb2, health_pb2_grpc` and `stub.Check(...)`; without them it reports `import-untyped`.

### Resolve once and dial the admitted addresses

`probe_grpc` first calls `vet_addresses(host, port, EgressLevel.PRIVATE)` inside `try/except`. `SSRFBlockedError` becomes a `FAIL` result with the exception message; `httpcore2.ConnectError` becomes a `FAIL` result that names the lookup failure. The probe then builds a channel for each returned IP literal in order, never for the host name. IPv6 literals are bracketed as `[addr]:port`; IPv4 uses `addr:port`. A single deadline `time.monotonic() + timeout` bounds the attempts, and each `Check` call gets the remaining time. A channel is closed in a `finally` block.

A `UNAVAILABLE` RpcError on an address continues to the next admitted address when one remains; the other codes and a successful response stop the loop. The `details` of every result keep `host`, `port` and `service`.

### Health status and error mapping

The call is `health_pb2_grpc.HealthStub(channel).Check(health_pb2.HealthCheckRequest(service=service), timeout=remaining)`. A local run with `grpcio` 1.86.1 and `grpcio-health-checking` 1.86.1 showed these outcomes:

- A gRPC server without a health servicer returns `grpc.StatusCode.UNIMPLEMENTED` with details `Method not found!`.
- A health servicer returns `NOT_FOUND` with empty details for an unknown service name.
- A health servicer with no entry for the empty name returns `SERVING` for the empty name by default; `NOT_SERVING` comes back as a normal response status.
- An HTTP/1 listener returns `grpc.StatusCode.UNAVAILABLE` with details that mention `Failed parsing HTTP/2`.

The result mapping is:

| Outcome | Status | Message shape |
| --- | --- | --- |
| Response status `SERVING` | `PASS` | `gRPC service '<service>' is SERVING on <target>`; with no service, `gRPC health is SERVING on <target>` |
| Response status `NOT_SERVING` | `FAIL` | `gRPC service '<service>' is NOT_SERVING on <target>`; with no service, `gRPC overall health is NOT_SERVING on <target>` |
| Other response status (`UNKNOWN`, `SERVICE_UNKNOWN`) | `FAIL` | names the status and the service when given |
| RpcError `NOT_FOUND` | `FAIL` | `gRPC service '<service>' not found on <target>`; with no service, `gRPC health status not found on <target>` |
| RpcError `UNIMPLEMENTED` | `FAIL` | `gRPC health service is not available on <target>` |
| RpcError `DEADLINE_EXCEEDED` or the deadline passed | `TIMEOUT` | `gRPC health check timed out after <timeout>s on <target>` |
| Other RpcError, including `UNAVAILABLE` after the last address | `FAIL` | `gRPC health check failed on <target>: <code>: <details>` |

The `details` dictionary adds `health_status` for a response status and `grpc_status` for an RpcError. Message text is passed through `_truncate` as the existing probes do.

### Service propagation

Add `service: str = ""` to the `probe` command as `--service` with `HELP.sandbox.probe_service`. Add `grpc_service: str = ""` to `run_sandbox_probes`, `WorkloadSandboxEngine.probe` and `_dispatch_probes_for_port`; `_dispatch_probes_for_port` calls `probe_grpc(host, port, service=grpc_service, timeout=timeout)`. The command passes `grpc_service=service` to both `engine.probe` and `run_sandbox_probes`. Default values keep every existing caller unchanged.

### Tests with local servers

In `tests/sandbox/test_sandbox_probe.py`, add a fixture that starts `grpc.server(ThreadPoolExecutor(max_workers=2))` on `127.0.0.1:0`, registers a `HealthServicer` subclass that appends `request.service` to a list and delegates `Check`, yields the host, port and servicer, and stops the server in `finally`. Set service statuses through `servicer.set(service, health_pb2.HealthCheckResponse.SERVING)` and `NOT_SERVING`.

The test cases cover:

- CLI `devops sandbox probe <registered> --protocol grpc --service checkout` gives exit 0, `PASS` and a recorded request `checkout`; the same command with no `--service` records an empty string.
- `probe_grpc` with a `SERVING` service gives `PASS`; with `NOT_SERVING` for `checkout` gives `FAIL` and a message that contains `checkout`.
- `probe_grpc` against the existing `http_server` fixture gives `FAIL`; this test fails before the change because the old probe returns `PASS`.
- A plain `grpc.server` with no health servicer gives `FAIL` with `health service is not available`.
- A named service the health servicer does not know gives `FAIL` and names the service.
- A health servicer with a delayed `Check` gives `TIMEOUT` with a short timeout.
- `probe_grpc` on `metadata.google.internal` and a name scripted through `dns` to answer `169.254.169.254` gives `FAIL` with `cloud metadata` in the message.
- `cli("sandbox", "probe", "--help")` contains `--service` and `HELP.sandbox.probe_service`.
- The old `test_probe_grpc_reachability` socket-only test is deleted with the TCP-only behavior it covered; `test_probe_grpc_unreachable` stays as the refused-port case.

### Documents and checks

Add `probe_service: str = "Name of the gRPC service to check; empty checks the whole server."` to the sandbox help class (`src/devops_cli/lang/en/help.py`). Run `uv run devops docs generate` after the command and help change and commit the generated changes under `docs/commands/sandbox.md` and `docs/CLI_REFERENCE.md`. Verify with `uv run devops docs check` and the repository lint gate.

## Risks / Trade-offs

- [gRPC C-core starts threads and holds channels] → Close every channel in `finally`, bound the call by the probe timeout, and stop each test server in `finally`. The probe stays synchronous, like the existing TCP and HTTP probes.
- [A non-gRPC listener fails after the connection attempt, not before] → The RPC timeout bounds the wait; `UNAVAILABLE` and `UNKNOWN` map to `FAIL`, and the details keep the gRPC status.
- [Dialing IP literals skips TLS host-name verification] → The probe uses `grpc.insecure_channel` today and sends no credentials; TLS is a non-goal.
- [A package upgrade can change the stubs' generated version check] → Pin `grpcio` and `grpcio-health-checking` to the same release train (`1.86.1`) and update both with Renovate; the health package checks `GRPC_VERSION >= GRPC_GENERATED_VERSION`.
- [The new direct dependency adds weight to the wheel environment] → The issue asks for this standard client and it replaces the hand-written TCP-only check; the alternative of a custom client is rejected below.

## Migration Plan

No compatibility shim is needed because devops-cli is pre-1.0. Run `uv lock` and `uv sync --all-groups --all-extras` to install the new dependencies, regenerate the command documents, and let callers omit `--service` for the whole-server check.

## Rejected alternatives

- **Keep the TCP-only check and add a health call only when `--service` is given.** Rejected because `devops sandbox probe --protocol grpc` must not pass a server that speaks no gRPC, with or without a service name. The reproduction with `HTTPServer` returned `PASS` under the old `probe_grpc` (`src/devops_cli/sandbox/probe.py:310-331`), and `tests/sandbox/test_sandbox_probe.py:260-273` accepted that pass.
- **Write a custom gRPC health client or parse HTTP/2 directly.** Rejected because `grpcio-health-checking` 1.86.1 already ships `grpc_health/v1/health_pb2_grpc.py:class HealthStub`, `grpc_health/v1/health.py:class HealthServicer` and the `SERVING`/`NOT_SERVING` enum. A custom client would need HTTP/2 framing, protobuf messages and a local servicer for tests; AGENTS.md rule 3 prefers the open tool.
- **Open a gRPC channel on the host name.** Rejected because gRPC core resolves the name itself, after `vet_addresses`, which reopens the resolve-once rule of `SECURITY.md` rule 2 and `src/devops_cli/http/egress.py:195-210`. Vetting the addresses once and dialing the returned IP literals keeps the check and the dial on the same answer.
- **Name the option `--grpc-service`.** Rejected because `devops sandbox probe` probes several protocols and the issue asks for `--service`; `probe_grpc` already names its argument `service` (`src/devops_cli/sandbox/probe.py:310`).
- **Map every non-`SERVING` result to one generic failure message.** Rejected because the acceptance criteria require distinct messages for `NOT_SERVING`, a missing health service, an unknown service name and a non-gRPC listener. `NOT_FOUND`, `UNIMPLEMENTED` and response statuses come from the standard protocol and carry those distinctions (`grpc_health/v1/health.py:HealthServicer.Check`).
- **Use `ignore_missing_imports` for `grpc` and `grpc_health`.** Rejected because the maintained `types-grpcio` and `types-grpcio-health-checking` packages make `mypy --strict` pass with real types; a local strict run failed with `import-untyped` before the stubs and passed with them.
