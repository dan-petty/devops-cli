# Hosted Gateway Call Names Its Provider as Backend

## Why

Hosted gateway calls do not send the `x-litellm-model-api-base` header (`served_by`), so `backend_name(served_by)` returns an empty string on `devops_cli_ai_requests_total`, `devops_cli_ai_tokens_total`, and `devops_cli_ai_spend_usd_total`. Operators cannot tell which hosted provider served a gateway call from the `backend` label or ledger row.

## What Changes

- Add `backend_label(served_by, served_model)` in `src/devops_cli/telemetry/instruments.py` to return the host label from `served_by` first, or else the first segment of `served_model`, or `""`.
- Store `backend` on `SpendRecord` and `ai_spend_records` (with idempotent migration in `SpendLedger`), defaulting to `backend_label(served_by, served_model)`.
- Use `backend_label(served_by, served_model)` once in `track_request_spend` for both the ledger row `backend` and the `backend` metric label.
- Add unit tests covering OpenRouter, Anthropic, Gemini, Ollama (`api_base` priority), unprefixed models, missing headers, and legacy DB migration.

## Capabilities

### Modified Capabilities

- `ai-spend-pricing`: Hosted gateway calls set the `backend` metric label and ledger row field to the LiteLLM provider prefix from `served_model` when `served_by` is absent.

## Impact

- `src/devops_cli/telemetry/instruments.py`
- `src/devops_cli/ai/spend/models.py`
- `src/devops_cli/ai/spend/ledger.py`
- `tests/telemetry/test_telemetry_instruments.py`
- `tests/ai/spend/test_ai_spend_ledger.py`
