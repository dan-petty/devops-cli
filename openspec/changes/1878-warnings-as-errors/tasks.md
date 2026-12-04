# Tasks

## 1. Enforce warnings as errors in pytest

Kind: behavior.

- [x] 1.1 Add negative-control warning policy test in `tests/test_warning_policy.py` and confirm it fails before updating `pyproject.toml`
  - Verification: `$ uv run devops ci test tests/test_warning_policy.py`
- [x] 1.2 Set `"error"` first in `pyproject.toml` `filterwarnings` with reasoned comments and third-party exception for `tree_sitter_dockerfile`
  - Verification: `$ uv run devops ci test tests/test_warning_policy.py tests/ai/ast/test_treesitter_native_symbols.py tests/ai/test_repomap.py`

## 2. Fix warning and leak sources across code and tests

Kind: behavior.

- [x] 2.1 Close leaked sockets and warnings in `src/devops_cli/valkey/client.py`, `src/devops_cli/docker/engine.py`, `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/telemetry/logfire.py`, `tests/support/logfire_isolation.py`, `tests/telemetry/test_telemetry_llm_content.py`, and `tests/telemetry/test_telemetry_logfire.py`
  - Verification: `$ uv run devops ci test tests/commands/test_valkey.py tests/docker/test_engine_contract.py tests/ai/rag/test_rag_qdrant.py tests/telemetry/test_library_spans.py tests/telemetry/test_telemetry_logfire.py tests/telemetry/test_telemetry_llm_content.py`
- [x] 2.2 Close loopback `httpx2` clients, `subprocess.Popen` stdio pipes, and `pydantic_graph` thread event loops cleanly across `tests/support/fakes/jev.py`, `src/devops_cli/ai/pydantic_ai_bridge.py`, `src/devops_cli/roadmap/decision_step.py`, `src/devops_cli/commands/ai.py`, `src/devops_cli/roadmap/intake/intake_jev.py`, `src/devops_cli/roadmap/duplicate_eval.py`, `tests/conftest.py`, and test modules
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_decision_step.py tests/roadmap/test_jev_job_result.py tests/roadmap/intake/test_roadmap_intake_jev.py tests/roadmap/test_roadmap_jev_eval.py tests/ai/test_jev_one_model_many_requests.py tests/commands/test_ai_cmd.py tests/github/test_github_session.py tests/k8s/test_k8s_tunnel.py`

## 3. Verify full test suite under strict warnings

Kind: other.

- [x] 3.1 Pass all six test shards and static quality gates with zero unexcepted warnings
  - Verification: `$ uv run devops openspec check`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
