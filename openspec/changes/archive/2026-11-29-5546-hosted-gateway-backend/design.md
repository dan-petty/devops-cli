# Design: Hosted Gateway Backend Label (#5546)

## Context

- `track_request_spend` (`src/devops_cli/ai/spend/ledger.py`) sets the metric label `"backend"` with `backend_name(served_by)`.
- LiteLLM sends `x-litellm-model-api-base` (`served_by`) only for deployments with `api_base` (such as Ollama), and sends `x-litellm-model-name` (`served_model`) for every gateway reply (such as `openrouter/deepseek/deepseek-v4.1-flash-1017:floor`).
- `SpendRecord` and `ai_spend_records` track `backend_info` (transport origin, e.g. `"gateway (cluster)"`), `served_by`, and `served_model`, but had no `backend` column.

## Decisions

1. **Helper placement and rule**: Add `backend_label(served_by, served_model=None)` beside `backend_name` in `src/devops_cli/telemetry/instruments.py`.
   - Call `backend_name(served_by)` first so local Ollama backends keep their host label (`ollama-48gib-fast`, not `ollama_chat`).
   - When `backend_name(served_by)` is empty and `served_model` has a non-empty prefix before `/`, return that first segment (e.g. `openrouter`, `anthropic`, `gemini`).
   - Otherwise return `""`.
2. **Single source for ledger and metrics**:
   - Add `backend: str = ""` to `SpendRecord` and column `backend TEXT NOT NULL DEFAULT ''` to `ai_spend_records` via `_ADDED_COLUMNS`.
   - In `track_request_spend`, resolve `backend = backend_label(served_by, served_model)` once and pass it to both `active_ledger.record_request(..., backend=backend)` and the metric `source["backend"]`.
   - In `SpendLedger.record_request`, accept `backend: str | None = None` and default `None` to `backend_label(served_by, served_model)`.

## Alternatives Considered

- Fixed list of hosted prefixes: rejected because new LiteLLM providers would fall back to `""`.
- Overwriting `backend_info`: rejected because `backend_info` holds the client/cache label relied on by existing tests.
