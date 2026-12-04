# Design

## Decisions

- **Put `"error"` first in `pyproject.toml` `filterwarnings`**: pytest applies filters sequentially via `warnings.filterwarnings`, where later entries override earlier entries. Putting `"error"` first turns every warning into an error unless a later reasoned rule explicitly ignores it, while keeping the three pre-existing explicit `error:` entries intact with explanatory comments (`pyproject.toml:438-442`).
- **Scope third-party `ignore` strictly to `tree_sitter` `int` argument deprecation**: `src/devops_cli/ai/ast/engine.py:592` calls `ts_mod.Language(getattr(grammar_mod, entry)())`. `tree_sitter_dockerfile==0.2.0` returns an `int` pointer, which `tree_sitter==0.27.0` warns about (`DeprecationWarning: int argument support is deprecated`). Filtering by both exact message and `DeprecationWarning` preserves strict failures for every other deprecation.
- **Fix internal leaks rather than ignoring `ResourceWarning` or `RuntimeWarning`**:
  - `_VettedConnection._connect` (`src/devops_cli/valkey/client.py:60-70`) closes `sock` on `BaseException`, not only `OSError`.
  - `_sdk_client` (`src/devops_cli/docker/engine.py`) walks the exception chain when `docker.DockerClient` construction fails and closes any `AF_UNIX` `socket.socket` left unclosed by third-party `docker==7.2.0`'s `UnixHTTPConnection.connect`.
  - `QdrantClient._ensure_payload_indexes` (`src/devops_cli/ai/rag/qdrant.py:738`) returns early when backed by `QdrantLocal`, matching local Qdrant's actual capabilities without spurious index warnings.
  - `LogfireBridge.configure` (`src/devops_cli/telemetry/logfire.py:82`), `quiet_logfire` (`tests/support/logfire_isolation.py:22`), and `tests/telemetry/test_telemetry_llm_content.py:233` set `distributed_tracing=True` so incoming context extraction emits no warning while `confine_api_propagation()` keeps outbound propagation disabled.
  - `JevFake.aclose_clients` (`tests/support/fakes/jev.py`) and `close_model_http_client` (`src/devops_cli/ai/pydantic_ai_bridge.py`) close loopback `httpx2.AsyncClient` instances on the active event loop that opened them before that loop closes.
  - Subprocess test helpers in `tests/github/test_github_session.py:400` and `tests/k8s/test_k8s_tunnel.py:70` wrap `subprocess.Popen` in a `with` statement to close pipes cleanly.
  - Shared helpers `close_thread_event_loop` and `managed_thread_event_loop` (`src/devops_cli/ai/pydantic_ai_bridge.py`) close non-closed thread event loops opened by third-party `pydantic_graph._utils.get_event_loop()` after shutting down async generators and the default executor, used by `decide_all` (`src/devops_cli/roadmap/decision_step.py`), `commands/ai.py`, `intake_jev.py`, `duplicate_eval.py`, and `tests/conftest.py`.

## Rejected alternatives

- **Add `ignore::DeprecationWarning` or `ignore::ResourceWarning`**: rejected because a category-wide ignore would silence future deprecations and file/socket/event-loop leaks across the whole codebase, defeating `#1878`.
- **Ignore `AF_UNIX` `socket.socket` `PytestUnraisableExceptionWarning` in `pyproject.toml` for `docker==7.2.0`**: rejected because an ignore matching `family=1, type=1, proto=0` would also mask `asyncio` socketpair or test UNIX socket leaks; closing the aborted connect socket inside `_sdk_client` fixes the leak without masking any warning category.
- **Add a test-only `filterwarnings` ignore for Logfire `Found propagated context` or Qdrant `Payload indexes have no effect`**: rejected because both originate in project configuration or calls (`src/devops_cli/telemetry/logfire.py:82`, `src/devops_cli/ai/rag/qdrant.py:729`) rather than unavoidable third-party behavior.
