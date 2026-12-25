# Tasks

## 1. Dependencies and typing

Kind: other. Reads: `pyproject.toml`, `uv.lock`. Changes: `pyproject.toml`, `uv.lock`.

- [ ] 1.1 Add `grpcio==1.86.1` and `grpcio-health-checking==1.86.1` to `[project].dependencies` in `pyproject.toml`. Add `"grpcio" = "grpc"` and `"grpcio-health-checking" = "grpc_health"` to `[tool.deptry] package_module_name_map`. Add `types-grpcio==1.86.1.20261217` and `types-grpcio-health-checking==1.86.0.20261217` to the `dev` dependency group. Run `uv lock` and `uv sync --all-groups --all-extras` to update `uv.lock` and install the packages. Do not add a mypy ignore: the type stubs make `mypy --strict` accept `grpc` and `grpc_health`.
  Verification: `$ uv run pre-commit run uv-lock-check --hook-stage manual --all-files && uv run python -c "import grpc, grpc_health; print(grpc.__version__)"`
- [ ] 1.2 Confirm the new imports have type information before the implementation grows.
  Verification: `$ uv run mypy --strict -c "import grpc; from grpc_health.v1 import health_pb2, health_pb2_grpc; print(grpc.__version__, health_pb2.HealthCheckResponse.SERVING, health_pb2_grpc.HealthStub)"`

## 2. Behavior: the gRPC probe checks the health protocol

Kind: behavior. Reads: `src/devops_cli/sandbox/probe.py`, `src/devops_cli/http/egress.py`, `tests/sandbox/test_sandbox_probe.py`. Changes: `src/devops_cli/sandbox/probe.py`, `tests/sandbox/test_sandbox_probe.py`.

- [ ] 2.1 Add the local-server fixtures and failing probe tests to `tests/sandbox/test_sandbox_probe.py`. Import `grpc`, `grpc_health.v1.health`, `health_pb2` and `health_pb2_grpc`. Add a fixture that starts `grpc.server(ThreadPoolExecutor(max_workers=2))` on `127.0.0.1:0`, registers a `HealthServicer` subclass that records `request.service` and delegates `Check`, yields `(host, port, servicer)`, and stops the server in `finally`. Add tests that `probe_grpc` gives `PASS` for a `SERVING` service with a message that names the service and `SERVING`; gives `FAIL` for `NOT_SERVING` on `checkout` with `checkout` and `NOT_SERVING` in the message; gives `FAIL` against the existing `http_server` fixture; gives `FAIL` against a plain `grpc.server` with no health servicer and `health service is not available` in the message; gives `FAIL` for an unknown service with the service name in the message; gives `TIMEOUT` for a delayed health servicer with a short timeout; gives `FAIL` with `cloud metadata` in the message for `probe_grpc("metadata.google.internal", 80)` and for a `dns`-scripted host that answers `169.254.169.254`; and passes a named service through `run_sandbox_probes(..., protocols=[ProbeProtocol.GRPC], grpc_service="checkout")` to the server. Delete `test_probe_grpc_reachability` (`:260-273`), which accepts the old TCP-only `PASS`; keep `test_probe_grpc_unreachable`.
  Verification: `$ uv run pytest -n 4 tests/sandbox/test_sandbox_probe.py` (the new probe tests fail before task 2.2)
- [ ] 2.2 Implement `probe_grpc` in `src/devops_cli/sandbox/probe.py`. Remove the TCP-only success path. Call `vet_addresses(host, port, EgressLevel.PRIVATE)` once, map `SSRFBlockedError` and `httpcore2.ConnectError` to `FAIL`, and for each admitted IP literal in order create `grpc.insecure_channel` with a bracketed IPv6 literal when needed, call `health_pb2_grpc.HealthStub(channel).Check(health_pb2.HealthCheckRequest(service=service), timeout=remaining)` under a single `time.monotonic() + timeout` deadline, and close the channel in `finally`. Continue to the next admitted address after `grpc.StatusCode.UNAVAILABLE` when one remains. Map `SERVING` to `PASS`; `NOT_SERVING` and other response statuses to `FAIL`; `NOT_FOUND` to `FAIL` with the service name; `UNIMPLEMENTED` to `FAIL` with `health service is not available`; `DEADLINE_EXCEEDED` or an expired deadline to `TIMEOUT`; and other `grpc.RpcError` codes to `FAIL` with the code and details. Name the service in failure and pass messages when one is given, put `health_status` or `grpc_status` in `details`, and pass messages through `_truncate`. Add `grpc_service: str = ""` to `run_sandbox_probes` and `_dispatch_probes_for_port`, and call `probe_grpc(host, port, service=grpc_service, timeout=timeout)` at the GRPC dispatch.
  Verification: `$ uv run pytest -n 4 tests/sandbox/test_sandbox_probe.py && uv run ruff check src/devops_cli/sandbox/probe.py && uv run mypy src/devops_cli/sandbox/probe.py`
- [ ] 2.3 Confirm deptry sees the new imports as declared dependencies and no unused dependency.
  Verification: `$ uv run pre-commit run deptry --hook-stage manual --all-files`

## 3. Behavior: the probe command names a gRPC service

Kind: behavior. Reads: `src/devops_cli/commands/sandbox.py`, `src/devops_cli/sandbox/engine.py`, `src/devops_cli/lang/en/help.py`, `tests/sandbox/test_sandbox_probe.py`. Changes: `src/devops_cli/commands/sandbox.py`, `src/devops_cli/sandbox/engine.py`, `src/devops_cli/lang/en/help.py`, `tests/sandbox/test_sandbox_probe.py`, generated `docs/commands/sandbox.md`, generated `docs/CLI_REFERENCE.md`.

- [ ] 3.1 Add the failing CLI and help tests to `tests/sandbox/test_sandbox_probe.py`. Register a sandbox with the health server port, run `cli("sandbox", "probe", "sandbox-grpc-1", "--protocol", "grpc", "--service", "checkout")`, and assert exit 0, `PASS` in the output, and that the servicer recorded `checkout`. Run the same command without `--service` and assert the servicer recorded the empty string. Assert `cli("sandbox", "probe", "--help")` exits 0 and its output contains `--service` and `HELP.sandbox.probe_service`.
  Verification: `$ uv run pytest -n 4 tests/sandbox/test_sandbox_probe.py` (the CLI tests fail before task 3.2)
- [ ] 3.2 Add the `--service` option and pass it through. In `src/devops_cli/lang/en/help.py`, add `probe_service: str = "Name of the gRPC service to check; empty checks the whole server."` beside `probe_protocol`. In `src/devops_cli/commands/sandbox.py`, add `service: Annotated[str, typer.Option("--service", help=HELP.sandbox.probe_service)] = ""` to `probe`, and pass `grpc_service=service` to both `engine.probe` and `run_sandbox_probes`. In `src/devops_cli/sandbox/engine.py`, add `grpc_service: str = ""` to `WorkloadSandboxEngine.probe` and pass it to `run_sandbox_probes`. Then run `uv run devops docs generate` and review each changed file under `docs/`.
  Verification: `$ uv run pytest -n 4 tests/sandbox/test_sandbox_probe.py && uv run ruff check src/devops_cli/commands/sandbox.py src/devops_cli/sandbox/engine.py src/devops_cli/lang/en/help.py && uv run mypy src/devops_cli/commands/sandbox.py src/devops_cli/sandbox/engine.py src/devops_cli/lang/en/help.py`
- [ ] 3.3 Check the regenerated documents and the help output. `docs/commands/sandbox.md` and `docs/CLI_REFERENCE.md` now include `--service` and its help text from `HELP.sandbox.probe_service`.
  Verification: `$ uv run devops docs check && uv run pre-commit run rumdl-check --hook-stage manual --all-files`

## 4. Integration checks

Kind: other. Reads: the changed files. Changes: none.

- [ ] 4.1 Run the affected suite and the repository lint gate over the changed tree.
  Verification: `$ uv run pytest -n 4 tests/sandbox/test_sandbox_probe.py && uv run pre-commit run deptry --hook-stage manual --all-files && uv run pre-commit run openspec-validate --all-files && make lint`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11382-check-a-grpc-target-with-the`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/sandbox/test_sandbox_probe.py` on `origin/main` and post in one comment on #11382 the result and the count of passed tests.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
