# Tasks

## 1. A model answers on each event loop

Kind: Python. Changes: `src/devops_cli/ai/providers/__init__.py`, `src/devops_cli/ai/models/ollama.py`, `src/devops_cli/ai/pydantic_ai_bridge.py`.

- [x] 1.1 Write tests with a real client and a server on loopback: three chat turns with the stream, three without it, a gateway model and an Ollama model that run again after their client closed, and three live gold cases
  - Verification: `$ uv run pytest -n 0 tests/ai/test_one_model_many_event_loops.py` (fails on the base)
- [x] 1.2 Make the provider the owner of the client that devops-cli builds
  - Verification: `$ uv run pytest -n 0 tests/ai/test_one_model_many_event_loops.py`

## 2. The owner of an event loop closes the client

Kind: Python. Changes: `src/devops_cli/commands/ai.py`, `src/devops_cli/roadmap/resolve_eval.py`.

- [x] 2.1 Close the client at the end of a chat turn and of a gold case
  - Verification: `$ uv run pytest -n 0 tests/ai/test_one_model_many_event_loops.py`
- [x] 2.2 Close the client also for a fallback model, after a refused request and after a stop at the spend cap
  - Verification: `$ uv run pytest -n 0 tests/ai/test_one_model_many_event_loops.py`
- [x] 2.3 Send three messages to `devops ai chat` with a model of the gateway: each one gets its reply
  - Verification: `$ printf 'one\ntwo\nthree\nexit\n' | devops ai chat --no-rag`

## 3. Documents

Kind: documents.

- [x] 3.1 Say in ARCHITECTURE.md who owns the client of a model
  - Verification: `$ grep -n provider_of_own_client ARCHITECTURE.md`
