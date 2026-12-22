# Proposal: #6003

## Why
Each streamed gateway call had a client first-token deadline (`ai.first_token_timeout_seconds`, 60 s). The gateway owns retries and fallbacks (#5965), and a queued local Ollama request can wait longer than 60 s with no fault.

## What Changes
- Remove `DEFAULT_AI_FIRST_TOKEN_TIMEOUT_SECONDS` from `src/devops_cli/config/defaults.py`.
- Remove `first_token_timeout_seconds` and `_check_timeout_nesting` from `AIConfig` in `src/devops_cli/config/settings.py`.
- Remove `first_token_timeout` and `first_event_timeout` from `GatewayCallModel` and `failed_before_first_event` in `src/devops_cli/ai/models/gateway.py` and caller in `src/devops_cli/ai/pydantic_ai_bridge.py`.
- Keep `ai.request_timeout_seconds` as the single outer deadline over all sends and stream reads, and keep the other four resend branches (`connect`/`pool`, in-stream error frame, cut stream, empty stream).
- Update `openspec/specs/ai-agent-stream-retry/spec.md`, tests, and regenerate `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`.

## Capabilities
- `ai-agent-stream-retry`: Removes the client first-token deadline requirements.

## Impact
No live ConfigMap override sets `ai.first_token_timeout_seconds` or `DEVOPS_CLI_AI_FIRST_TOKEN_TIMEOUT_SECONDS`.

## Feasibility
`dan-petty/homelab#306` is closed. Live ConfigMaps `devops-cli-config` and `devops-cli-config-overrides` hold no `first_token_timeout` or `FIRST_TOKEN_TIMEOUT` override.

## Existing Tool Considered
Removes client code and adds none; LiteLLM `stream_ttft_timeout` owns the gateway first-output deadline.
