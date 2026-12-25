# Tasks

## 1. Dependencies and typing

Kind: other. Reads: `pyproject.toml`, `uv.lock`. Changes: `pyproject.toml`, `uv.lock`.

- [x] 1.1 Add `grpcio==1.86.1` and `grpcio-health-checking==1.86.1` to `[project].dependencies` in `pyproject.toml`. Add `"grpcio" = "grpc"` and `"grpcio-health-checking" = "grpc_health"` to `[tool.deptry] package_module_name_map`. Add `types-grpcio==1.86.1.20261217` and `types-grpcio-health-checking==1.86.0.20261217` to the `dev` dependency group. Run `uv lock` and `uv sync --all-groups --all-extras`. Do not add a mypy ignore: the stubs make `mypy --strict` accept `grpc` and `grpc_health`.
  Verification: `$ uv run pre-commit run uv-lock-check --hook-stage manual --all-files && uv run python -c "import grpc, grpc_health; print(grpc.__version__)"`
- [x] 1.2 Confirm the new imports have type information before the implementation grows.
  Verification: `$ uv run mypy --strict -c "import grpc; from grpc_health.v1 import health_pb2, health_pb2_grpc; print(grpc.__version__, health_pb2.HealthCheckResponse.SERVING, health_pb2_grpc.HealthStub)"`

## 2. Behavior: the gRPC probe checks the health protocol

Kind: behavior. Reads: `src/devops_cli/sandbox/probe.py`, `src/devops_cli/sandbox/__init__.py`, `src/devops_cli/http/egress.py`, `tests/sandbox/test_sandbox_probe.py`, `tests/support/fakes/dns.py`. Changes: `src/devops_cli/sandbox/grpc_health.py`, `src/devops_cli/sandbox/probe.py`, `tests/sandbox/test_sandbox_probe.py`, `SECURITY.md`.

- [x] 2.1 Add the helpers `_RecordingHealth`, `_grpc_server`, `_silent_listener` and the fixture `health_server` of [design.md](design.md#tests-with-local-servers) to `tests/sandbox/test_sandbox_probe.py`. Use `ContextPropagatingThreadPoolExecutor` and `@typing.override` as it says. Add each test of its table that calls `probe_grpc`:
  - the health of `checkout`, of the empty name, of `stopped` and of `absent`, with the full message and the recorded name
  - a server with no health service
  - the `http_server` fixture
  - a silent listener with `timeout=0.2`
  - only the addresses of one lookup, with `dns.script("svc.example.com", ["127.0.0.3", "127.0.0.2", "127.0.0.1"], ["192.0.2.1"])`, `_silent_listener("127.0.0.2", port)`, the variables `grpc_proxy`, `https_proxy` and `http_proxy` set to `http://127.0.0.1:<refusing_port>`, `GRPC_ADDRESS_HTTP_PROXY` set to `127.0.0.1:<refusing_port>`, `GRPC_ADDRESS_HTTP_PROXY_ENABLED_ADDRESSES` set to `127.0.0.0/8`, and `timeout=0.5`. Expect `PASS`, `len(dns.lookups_of("svc.example.com")) == 1` and `servicer.requests == [""]`
  - an answer that ends the loop: `dns.add("svc.example.com", "127.0.0.1", "127.0.0.3")` and the service `stopped`. Expect the message with `NOT_SERVING`
  - the authority: a plain listener on 127.0.0.1 accepts one connection, sends the empty SETTINGS frame `bytes([0, 0, 0, 4, 0, 0, 0, 0, 0])` and reads until the client closes. Call `listener.settimeout(2.0)`, so that a probe that never connects fails the test and does not stop it
  - a cloud metadata name and a cloud metadata answer
  - a name that no lookup finds

  Delete `test_probe_grpc_reachability` (`:260-273`), which accepts the old `PASS` of a raw socket. Keep `test_probe_grpc_unreachable`.
  Verification: `$ uv run pytest -n 4 tests/sandbox/test_sandbox_probe.py` (before task 2.2, the test of the `http_server` fixture fails because the old probe gives `PASS`; the metadata tests are pins and pass)
- [x] 2.2 Write `src/devops_cli/sandbox/grpc_health.py` with `check_health` as [design.md](design.md#one-module-for-the-grpc-call) gives it, `_failed_call` for a `grpc.RpcError`, `_NO_PROXY` and `_STATUS_NAMES`. Replace the body of `probe_grpc` in `src/devops_cli/sandbox/probe.py` with the loop of [design.md](design.md#resolve-once-and-dial-the-admitted-addresses), and import `check_health` in the function. Build each message and the `details` from its [table](design.md#health-status-and-error-mapping). Add `_authority` and `_NEXT_ADDRESS_STATUSES`. Add `grpc_service: str = ""` to `run_sandbox_probes` and `grpc_service: str` to `_dispatch_probes_for_port`, and call `probe_grpc(host, port, service=grpc_service, timeout=timeout)`.
  Verification: `$ uv run pytest -n 4 tests/sandbox/test_sandbox_probe.py && uv run ruff check src/devops_cli/sandbox tests/sandbox/test_sandbox_probe.py && uv run mypy src/devops_cli/sandbox`
- [x] 2.3 Correct `SECURITY.md` rule 2. Add "and the gRPC check of the sandbox probe" after "Kept pre-flight checks (…)" in the first paragraph, which names the callers of `vet_addresses`. In the item "Kept pre-flight checks", add the sentence: "The gRPC check of `devops sandbox probe` dials each admitted address with gRPC, and takes no proxy from the environment."
  Verification: `$ grep -c "gRPC check of" SECURITY.md` prints 2, and `$ uv run pre-commit run rumdl-check --hook-stage manual --all-files`
- [x] 2.4 Confirm deptry sees the new imports as declared dependencies and no unused dependency.
  Verification: `$ uv run pre-commit run deptry --hook-stage manual --all-files`

## 3. Behavior: the probe command names a gRPC service

Kind: behavior. Reads: `src/devops_cli/commands/sandbox.py`, `src/devops_cli/sandbox/engine.py`, `src/devops_cli/lang/en/help.py`, `tests/sandbox/test_sandbox_probe.py`. Changes: `src/devops_cli/commands/sandbox.py`, `src/devops_cli/sandbox/engine.py`, `src/devops_cli/lang/en/help.py`, `tests/sandbox/test_sandbox_probe.py`, generated `docs/commands/sandbox.md`.

- [x] 3.1 Add the failing command tests to `tests/sandbox/test_sandbox_probe.py`. Register a sandbox with the port of `health_server`. Run `cli("sandbox", "probe", <target>, "--protocol", "grpc")` with `--service checkout` and with no option, each for the target `sandbox-grpc-1` and for the target `127.0.0.1:<port>`. Assert exit 0, `PASS` in the output and the recorded name. Add a servicer whose `Check` calls `context.abort(grpc.StatusCode.INTERNAL, "[/run/db] refused")`, and assert exit 1 and `INTERNAL: [/run/db] refused` in the output, after a join of its words with one space. Run the command for the target `[fd00:ec2::254]:9` with `--timeout 0.2`, and assert one line `Probe Results: [fd00:ec2::254]:9` and one line whose first two words are `GRPC` and `[fd00:ec2::254]:9`. Assert `cli("sandbox", "probe", "--help")` exits 0 and its output contains `--service`.
  Verification: `$ uv run pytest -n 4 tests/sandbox/test_sandbox_probe.py` (the new command tests fail before task 3.2)
- [x] 3.2 Add the `--service` option and pass it through. In `src/devops_cli/lang/en/help.py`, add `probe_service: str = "Name of the gRPC service to check. Empty checks the whole server."` after `probe_protocol`. In `src/devops_cli/commands/sandbox.py`, add `service: Annotated[str, typer.Option("--service", help=HELP.sandbox.probe_service)] = ""` to `probe`, pass `grpc_service=service` to both `engine.probe` and `run_sandbox_probes`, and use `escape_text` for `r.message or "-"`, for `r.target` and for `report.target` of the title in `_render_probe_report`. In `src/devops_cli/sandbox/engine.py`, add `grpc_service: str = ""` to `WorkloadSandboxEngine.probe` and pass it to `run_sandbox_probes`. Then run `uv run devops docs generate`.
  Verification: `$ uv run pytest -n 4 tests/sandbox/test_sandbox_probe.py && uv run ruff check src/devops_cli/commands/sandbox.py src/devops_cli/sandbox src/devops_cli/lang/en/help.py tests/sandbox/test_sandbox_probe.py && uv run mypy src/devops_cli/commands/sandbox.py src/devops_cli/sandbox src/devops_cli/lang/en/help.py`
- [x] 3.3 Check the generated documents. `docs/commands/sandbox.md` now has the `--service` option and its help text. `docs/CLI_REFERENCE.md` lists no options and does not change.
  Verification: `$ grep -c -- "--service" docs/commands/sandbox.md && uv run devops docs check && uv run pre-commit run rumdl-check --hook-stage manual --all-files`

## 4. Integration checks

Kind: other. Reads: the changed files. Changes: none.

- [x] 4.1 Run the affected suite and the repository lint gate over the changed tree.
  Verification: `$ uv run pytest -n 4 tests/sandbox tests/invariants && uv run pre-commit run deptry --hook-stage manual --all-files && uv run pre-commit run openspec-validate --all-files && make lint`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11382-check-a-grpc-target-with-the`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/sandbox/test_sandbox_probe.py` on `origin/main` and post in one comment on #11382 the result and the count of passed tests.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
