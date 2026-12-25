# Design

## Context

See `proposal.md` for the defect. The state that shapes the approach:

- `probe_grpc` (`src/devops_cli/sandbox/probe.py:310-331`) calls `probe_tcp`, ignores the `service` argument in the request, and returns `PASS` with `gRPC listener active` for any open TCP port. Its caller `_dispatch_probes_for_port` (`:499-500`) passes no service, and `run_sandbox_probes` (`:376-410`) has no service parameter.
- The command `probe` (`src/devops_cli/commands/sandbox.py:418-499`) has no `--service` option. A registered sandbox goes through `WorkloadSandboxEngine.probe` (`src/devops_cli/sandbox/engine.py:536-563`); a raw `host:port` target calls `run_sandbox_probes` directly (`commands/sandbox.py:486-499`). Help text lives in `src/devops_cli/lang/en/help.py:3239-3244`.
- `probe_tcp` dials through `VettingBackend` (`src/devops_cli/http/egress.py:214`), which resolves the target once with `vet_addresses` (`egress.py:184`) and dials each admitted IP literal in turn, each with the full timeout. `SECURITY.md` rule 2 requires a client to resolve a host one time, at the connect, and dial only admitted addresses; cloud metadata addresses are refused at every level.
- `uv.lock:1438-1439` has `grpcio` 1.86.0 only through `qdrant-client` (`uv.lock:3526-3538`); `grpc_health` is not installed. `pyproject.toml:454-456` maps package names that differ from their import name for deptry.
- `tests/sandbox/test_sandbox_probe.py:260-273` asserts that a raw socket listener gives `PASS` or `SKIPPED`; this test encodes the defect and is replaced.

## Goals / Non-Goals

**Goals:**

- The gRPC check calls `grpc.health.v1.Health/Check` with the requested service and timeout, and reports `PASS` only for `SERVING`.
- A person can name the service with `devops sandbox probe --service <name>`, and the name reaches the request for both a registered sandbox and a raw target.
- Each failure that the issue names has its own message: `NOT_SERVING`, non-gRPC listener, missing health service, unknown service name, refused address and timeout.
- The probe preserves the existing resolve-once and private-egress rules.
- Direct dependencies, type-checking stubs, the lockfile, help text and generated command documents are current.
- The test of the open TCP port fails on the tree before the change.

**Non-Goals:**

- No TLS or credential support for gRPC. The channel is plaintext, as the issue asks for no more.
- No gRPC reflection, `Health/Watch` streaming, or a list of services.
- No change to TCP, HTTP or OpenAPI probes, to `plan_sandbox_probe` or to the dry-run plan shape.
- No change to `sandbox traces --probe`, which runs the TCP and HTTP probes only.

## Decisions

### Package and typing setup

Add `grpcio==1.86.1` and `grpcio-health-checking==1.86.1` to `[project].dependencies`. `grpcio-health-checking` 1.86.1 requires `grpcio>=1.86.1` and `protobuf<8.0.0,>=7.35.1` (PyPI metadata); the lock already holds protobuf 7.37.0, so `uv lock` moves `grpcio` from 1.86.0 to 1.86.1 and adds the health package. The package is Apache-2.0 and publishes cp315 wheels.

Add `"grpcio" = "grpc"` and `"grpcio-health-checking" = "grpc_health"` to `[tool.deptry] package_module_name_map` (`pyproject.toml:455`), because deptry compares normalized package names with import names. Add `types-grpcio==1.86.1.20261217` and `types-grpcio-health-checking==1.86.0.20261217` to the `dev` dependency group. With those stubs, `mypy --strict` accepts `import grpc`, `from grpc_health.v1 import health_pb2, health_pb2_grpc` and `stub.Check(...)`; without them it reports `import-untyped`.

### One module for the gRPC call

The new module `src/devops_cli/sandbox/grpc_health.py` holds the `Health/Check` call and its result. `probe_grpc` imports it at the call, because `devops_cli/sandbox/__init__.py` imports `probe.py`: an import of `grpc` at the top of `probe.py` would add 70 to 95 ms to each command that imports the package. Two small functions also keep the complexity of `probe_grpc` at or below 10.

```python
def check_health(
    address: str, authority: str, service: str, timeout: float
) -> tuple[ProbeStatus, str, str]:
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
```

It gives the probe status, the text of the message and the name of the gRPC status. The channel options are necessary:

- **`_NO_PROXY = (("grpc.enable_http_proxy", 0), ("grpc.address_http_proxy_enabled_addresses", ""))`.** gRPC has two proxy settings, and each option stops one of them. Without the first, gRPC reads `grpc_proxy`, `https_proxy` and `http_proxy`. Without the second, it reads `GRPC_ADDRESS_HTTP_PROXY` and `GRPC_ADDRESS_HTTP_PROXY_ENABLED_ADDRESSES`. It then sends `CONNECT <address>` to that proxy. So the probe dials an address that it did not vet, and a healthy server fails when the proxy refuses. Do not use the option `grpc.address_http_proxy` with an empty value: it also stops the proxy, but gRPC then prints an error line in each run. `SECURITY.md` rule 2 says that the clients ignore these variables.
- **`grpc.default_authority`.** Without it, the authority of the request is the IP address. A server that routes by host name then refuses the request. `probe_http` also sends the name.

The stubs type the return value of `Check` as unknown, so the local variable `response` has its type written out. `_STATUS_NAMES` maps each number of `HealthCheckResponse.ServingStatus.items()` to its name. A number that the client does not know is printed as it is, because `ServingStatus.Name()` raises `ValueError` for it.

### Resolve once and dial the admitted addresses

`probe_grpc` does what `probe_tcp` does through `VettingBackend`: it resolves the host one time, and dials each admitted address in turn with the full timeout. It never gives the host name to gRPC.

```python
target = _authority(host, port)
start = time.perf_counter()
status, text, grpc_status = ProbeStatus.FAIL, "", None  # The result when no call was made.
try:
    for address in vet_addresses(host, port, EgressLevel.PRIVATE):
        status, text, grpc_status = check_health(
            _authority(address, port), target, service, timeout
        )
        if grpc_status not in _NEXT_ADDRESS_STATUSES:
            break
except SSRFBlockedError as exc:
    text = exc.message
except httpcore2.ConnectError as exc:
    text = f"the lookup of the host failed: {exc}"
```

- `_authority(host, port)` gives `host:port`, and `[host]:port` for an IPv6 address.
- `_NEXT_ADDRESS_STATUSES = ("UNAVAILABLE", "DEADLINE_EXCEEDED")`: no gRPC server answered at the address. Each other status is an answer, so the loop ends.
- The timeout is a limit for each address, not for the whole probe. With one limit for all, an address that drops the packets uses all the time, and the probe reports `TIMEOUT` for a server that `probe_tcp` reaches at the next address.

### Health status and error mapping

A local run with `grpcio` 1.86.1 and `grpcio-health-checking` 1.86.1 showed these results:

- A gRPC server without a health servicer returns `UNIMPLEMENTED` with details `Method not found!`.
- A health servicer returns `NOT_FOUND` with empty details for an unknown service name.
- A health servicer returns `SERVING` for the empty name by default. `NOT_SERVING` is a normal response status.
- An HTTP/1 listener gives `UNAVAILABLE` with details that hold `Failed parsing HTTP/2`.
- A listener that accepts the connection and never answers gives `DEADLINE_EXCEEDED`.

Each message has one form: `<subject> on <target>: <text>`. The subject is `gRPC service '<service>'`, or `gRPC server` when no service is given. So each message names the requested service, also a failure.

| Outcome | Status | Text |
| --- | --- | --- |
| Response status `SERVING` | `PASS` | `SERVING` |
| Each other response status | `FAIL` | the name of the status, such as `NOT_SERVING` |
| `NOT_FOUND` | `FAIL` | `the health service does not know the service` |
| `UNIMPLEMENTED` | `FAIL` | `the health service is not available` |
| `DEADLINE_EXCEEDED` | `TIMEOUT` | `no answer after <timeout>s` |
| Each other status code | `FAIL` | `<code>: <details>` |
| Refused address | `FAIL` | the message of `SSRFBlockedError` |
| Failed lookup | `FAIL` | `the lookup of the host failed: <error>` |

The `details` of the result hold `host`, `port`, `service` and `grpc_status`. `grpc_status` is the name of the response status or of the status code, and `None` when no call was made. `_truncate` limits the message, as in the other probes.

### Print the message as text

`_render_probe_report` (`src/devops_cli/commands/sandbox.py:378-399`) gives `r.message` to a Rich table, which reads `[...]` as markup. This change is the first that puts free text of a server into the message. A server that ends the call with the details `[/run/db] refused` makes the command stop with `closing tag '[/run/db]' doesn't match any open tag`, and print no result.

The target of a gRPC result has brackets for an IPv6 address. Rich reads `[fd00:ec2::254]` as a tag and removes it, so the column shows `:50051` only.

The row uses `escape_text(r.message or "-")` and `escape_text(r.target)`, and the title uses `escape_text(report.target)`. The module already imports `escape_text`.

### Service propagation

Add `service: str = ""` to the `probe` command as `--service` with `HELP.sandbox.probe_service`. Add `grpc_service: str = ""` to `run_sandbox_probes`, `WorkloadSandboxEngine.probe` and `_dispatch_probes_for_port`; `_dispatch_probes_for_port` calls `probe_grpc(host, port, service=grpc_service, timeout=timeout)`. The command passes `grpc_service=service` to both `engine.probe` and `run_sandbox_probes`. Default values keep every existing caller unchanged.

### Tests with local servers

In `tests/sandbox/test_sandbox_probe.py`:

- `_RecordingHealth(health.HealthServicer)` appends `request.service` to `requests` in `Check` and then calls the base method. Decorate `Check` with `@typing.override`: the function-name rule of Ruff accepts a capital letter only then.
- `_grpc_server(servicer)` is a context manager that starts a server on `127.0.0.1:0`, gives its port and stops it in `finally`. With `None`, the server has no health service. Its pool is `devops_cli.telemetry.ContextPropagatingThreadPoolExecutor`, because Ruff refuses `concurrent.futures.ThreadPoolExecutor` (TID251).
- `_silent_listener(address, port=0)` listens on a TCP port and never accepts, so a client connects and gets no answer.
- Fixture `health_server` gives the port and the servicer of a server with `checkout` as `SERVING` and `stopped` as `NOT_SERVING`.

| Test | Proof |
| --- | --- |
| `checkout`, the empty name, `stopped` and `absent` | the status and the full message of each, and the recorded name |
| a server with no health service | `FAIL` and `the health service is not available` |
| the `http_server` fixture | `FAIL`. Before the change it gives `PASS` |
| a silent listener with `timeout=0.2` | `TIMEOUT` |
| `svc.example.com` answers `127.0.0.3`, `127.0.0.2` and `127.0.0.1`, and `192.0.2.1` at a second lookup. `127.0.0.3` refuses the connection, and a silent listener has the same port on `127.0.0.2`. The three proxy variables and `GRPC_ADDRESS_HTTP_PROXY` name `refusing_port`, and `GRPC_ADDRESS_HTTP_PROXY_ENABLED_ADDRESSES` is `127.0.0.0/8` | `PASS`, one lookup and one recorded request. The test fails without each of the two proxy options, with a dial of the host name, and with no step to the next address after `UNAVAILABLE` or `DEADLINE_EXCEEDED` |
| `svc.example.com` answers `127.0.0.1` and `127.0.0.3`, with the service `stopped` | `NOT_SERVING`: an answer ends the loop |
| a listener that sends one empty HTTP/2 SETTINGS frame and keeps what it reads | the bytes hold `svc.example.com:<port>` |
| `metadata.google.internal`, and a name that answers `169.254.169.254` | `FAIL` and `cloud metadata`. This is a pin: it also passes before the change |
| a name that no lookup finds | `FAIL` and `the lookup of the host failed` |
| the command for a registered sandbox and for a raw `host:port`, with `--service checkout` and with no option | exit 0, `PASS`, and the recorded name |
| the command for a server that ends the call with the details `[/run/db] refused` | exit 1, and `INTERNAL: [/run/db] refused` in the output. The text `[/run/db]` alone proves nothing, because the error of Rich also holds it |
| the command for the target `[fd00:ec2::254]:9` | the line `Probe Results: [fd00:ec2::254]:9`, and a line that starts with `GRPC` and `[fd00:ec2::254]:9`. The message also holds the address, so a search in the full output proves nothing |

A test that calls a gRPC server stops on the old source at the network guard: the C core of gRPC opens the port, so the guard does not know it and refuses the TCP connection of the old probe. The HTTP listener is the test that shows the defect itself.

### Documents and checks

Add `probe_service: str = "Name of the gRPC service to check. Empty checks the whole server."` to the sandbox help class (`src/devops_cli/lang/en/help.py`). `uv run devops docs generate` then changes `docs/commands/sandbox.md` only: `docs/CLI_REFERENCE.md` lists each command and no option.

`SECURITY.md` rule 2 lists the callers of `vet_addresses` and the clients that do not dial through httpx2. The gRPC check becomes both, so the change adds it to both lists.

## Risks / Trade-offs

- [A target with several dead addresses takes the timeout one time for each] → `probe_tcp` has the same limit, and a sandbox has one address.
- [gRPC C-core starts threads and holds channels] → The `with` block closes each channel, and each test stops its server. The probe stays synchronous, as the TCP and HTTP probes are.
- [A package upgrade can change the version check of the generated code] → Pin `grpcio` and `grpcio-health-checking` to the same release, `1.86.1`. The health package checks `GRPC_VERSION >= GRPC_GENERATED_VERSION`.
- [The new direct dependency adds weight] → `grpcio` is already in the lock through `qdrant-client`. The health package is small, and the issue asks for it.

## Migration Plan

No compatibility shim is needed because devops-cli is pre-1.0. Run `uv lock` and `uv sync --all-groups --all-extras` to install the new dependencies, regenerate the command documents, and let callers omit `--service` for the whole-server check.

## Rejected alternatives

- **One channel for all addresses with the target `ipv4:<a>:<port>,<b>:<port>`.** gRPC then tries the next address after 250 ms. Rejected because one target holds one address family only, so `localhost` with `::1` and `127.0.0.1` needs a loop all the same.
- **Keep the TCP-only check and add a health call only when `--service` is given.** Rejected because `devops sandbox probe --protocol grpc` must not pass a server that speaks no gRPC, with or without a service name. The reproduction with `HTTPServer` returned `PASS` under the old `probe_grpc` (`src/devops_cli/sandbox/probe.py:310-331`), and `tests/sandbox/test_sandbox_probe.py:260-273` accepted that pass.
- **Write a custom gRPC health client or parse HTTP/2 directly.** Rejected because `grpcio-health-checking` 1.86.1 already ships `grpc_health/v1/health_pb2_grpc.py:class HealthStub`, `grpc_health/v1/health.py:class HealthServicer` and the `SERVING`/`NOT_SERVING` enum. A custom client would need HTTP/2 framing, protobuf messages and a local servicer for tests; AGENTS.md rule 3 prefers the open tool.
- **Open a gRPC channel on the host name.** Rejected because gRPC core resolves the name itself, after `vet_addresses`, which breaks the resolve-once rule of `SECURITY.md` rule 2. Vetting the addresses once and dialing the returned IP literals keeps the check and the dial on the same answer.
- **Name the option `--grpc-service`.** Rejected because `devops sandbox probe` probes several protocols and the issue asks for `--service`; `probe_grpc` already names its argument `service` (`src/devops_cli/sandbox/probe.py:310`).
- **Map every non-`SERVING` result to one generic failure message.** Rejected because the acceptance criteria require distinct messages for `NOT_SERVING`, a missing health service, an unknown service name and a non-gRPC listener. `NOT_FOUND`, `UNIMPLEMENTED` and response statuses come from the standard protocol and carry those distinctions (`grpc_health/v1/health.py:HealthServicer.Check`).
- **Use `ignore_missing_imports` for `grpc` and `grpc_health`.** Rejected because the maintained `types-grpcio` and `types-grpcio-health-checking` packages make `mypy --strict` pass with real types; a local strict run failed with `import-untyped` before the stubs and passed with them.
