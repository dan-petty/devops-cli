## Tasks

- [x] 1. Define `AI_CALL_PATHS` and `validate_ai_call_path` in `src/devops_cli/telemetry/instruments.py` and document `call_path` on `AI_REQUESTS_TOTAL`.
- [x] 2. Add `call_path` to `SpendRecord`, `SpendLedger` schema/migration, `record_request`, and `track_request_spend`, validating before any write or metric emit.
- [x] 3. Pass explicit `call_path` values from `LLMClient` chat/stream, transport failed attempts, pydantic-ai agent factory/runs, and `EmbeddingClient`.
- [x] 4. Regenerate `docs/TELEMETRY.md` and add tests covering counter labels, ledger rows, unknown-value rejection, legacy migration, and real client paths.
