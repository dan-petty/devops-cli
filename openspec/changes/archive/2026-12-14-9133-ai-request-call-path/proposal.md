# Proposal: Record the call path of each AI request (#9133)

## Why

The `devops_cli_ai_requests_total` counter and spend ledger rows carry no label naming the client code path that issued the request, leaving calls with an empty `backend` unattributable.

## What Changes

- Define a closed `AI_CALL_PATHS` tuple (`llm_client_chat`, `llm_client_stream`, `pydantic_ai`, `embeddings`) and validator in `src/devops_cli/telemetry/instruments.py`, and document `call_path` on `AI_REQUESTS_TOTAL` (regenerating `docs/TELEMETRY.md`).
- Add `call_path` to `SpendRecord`, `ai_spend_records` (with in-place migration defaulting existing rows to `""`), `SpendLedger.record_request`, `track_request_spend`, and `devops_cli_ai_requests_total`.
- Reject unknown `call_path` values with `ValueError` before emitting metrics or writing ledger rows.
- Pass explicit `call_path` values from `LLMClient` (`chat`, cache hit, `stream`), failed-attempt transport recording, `pydantic_ai` agent hooks/runs, and `EmbeddingClient`.
