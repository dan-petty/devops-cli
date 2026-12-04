# Proposal: #1878

## Why

`filterwarnings` in `pyproject.toml:438-442` holds only three narrow `error:` entries, so every other warning lets its pytest run pass as noise (#1878). New resource leaks, propagation warnings, and dependency deprecations accumulate silently until an upstream release removes the API or exhausts file descriptors.

## What Changes

- Put `"error"` first in `tool.pytest.ini_options.filterwarnings` in `pyproject.toml` so every warning fails the test run by default, while keeping the existing three `error:` rules with comments.
- Add a reasoned `ignore` rule after `"error"` for the third-party `tree_sitter` 0.27.0 / `tree_sitter_dockerfile` 0.2.0 `DeprecationWarning` (`int argument support is deprecated`) triggered at `src/devops_cli/ai/ast/engine.py:592`.
- Add a negative-control test in `tests/test_warning_policy.py` (using `pytester`) that proves an unexcepted `DeprecationWarning` fails under the project `filterwarnings`.
- Fix internal warning and resource-leak sources at their origin instead of adding blanket ignores:
  - Close the socket in `src/devops_cli/valkey/client.py` on any exception in `_VettedConnection._connect`.
  - Skip payload index creation on `QdrantLocal` in `src/devops_cli/ai/rag/qdrant.py`, because local Qdrant emits `UserWarning` and has no effect for payload indexes.
  - Pass `distributed_tracing=True` to `logfire.configure` in `src/devops_cli/telemetry/logfire.py`, `tests/support/logfire_isolation.py`, and `tests/telemetry/test_telemetry_llm_content.py` (and update `tests/telemetry/test_telemetry_logfire.py`) so incoming traceparent extraction stops emitting `RuntimeWarning`.
  - Close failed `AF_UNIX` connect sockets left by third-party `docker.transport.unixconn.UnixHTTPConnection.connect` in `src/devops_cli/docker/engine.py`.
  - Close `httpx2.AsyncClient` HTTP clients cleanly in `tests/support/fakes/jev.py`, `src/devops_cli/roadmap/intake/intake_jev.py`, `tests/ai/test_jev_one_model_many_requests.py`, `tests/roadmap/test_roadmap_decision_step.py`, and `tests/roadmap/test_jev_job_result.py`.
  - Use context managers for `subprocess.Popen` stdio pipes in `tests/github/test_github_session.py` and `tests/k8s/test_k8s_tunnel.py`.
  - Close thread-local event loops (and their async generators) opened by third-party `pydantic_graph._utils.get_event_loop()` via shared helpers in `src/devops_cli/ai/pydantic_ai_bridge.py` used by `src/devops_cli/roadmap/decision_step.py`, `src/devops_cli/commands/ai.py`, `src/devops_cli/roadmap/intake/intake_jev.py`, `src/devops_cli/roadmap/duplicate_eval.py`, and `tests/conftest.py`.
- This change modifies pytest test configuration, test fixtures/tests, and internal cleanup without altering any consumer-facing CLI command, option, or message, so it sets `skip_specs: true` in `.openspec.yaml`.
- The change fits one pull request. Per the owner decision on `#8041`/`#8042` noted on `#1878`, adding a `ty`/`uv-check` row to `src/devops_cli/commands/ci.py` is out of scope.

## Capabilities

None (`skip_specs: true`; internal test policy and cleanup only).

## Impact

- Any new test or code path in `pytest` that emits an unexcepted warning fails CI immediately.
- Test and internal callers no longer leak sockets, stdio pipes, HTTP clients, or `asyncio` event loops across tests.

## Feasibility

- Confirmed in `pyproject.toml:438-442`: only three `error:` filters exist today.
- Verified across all 6 full-suite test shards after fixes (`24,431 passed, 0 failed`): all unexcepted warnings, resource leaks, and event-loop leaks are resolved.
- Checked `pydantic-ai` `2.77.0` tests under `-W error`: all 158 tests in the five previously failing provider/thinking files already pass with zero warnings.

## Existing Tool Considered

Uses pytest's built-in `filterwarnings` option and `pytester` plugin (`pyproject.toml` and `pytest` 9.x), plus Python standard library context managers and `asyncio` loop/asyncgen shutdown. No custom warning runner or harness is built, and no existing internal code is deleted.
