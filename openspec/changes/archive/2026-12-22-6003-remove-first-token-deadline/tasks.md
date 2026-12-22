# Tasks

## 1. Behavior

- [x] 1.1 Remove `DEFAULT_AI_FIRST_TOKEN_TIMEOUT_SECONDS`, `first_token_timeout_seconds`, `_check_timeout_nesting`, `first_token_timeout`, and `first_event_timeout`
  - Verification: `$ uv run pytest tests/ai/models/test_gateway_call.py tests/ai/client/test_roadmap_agent_run.py tests/security/test_config_declarations.py`
- [x] 1.2 Verify no live ConfigMap holds a first-token deadline override
  - Verification: `$ kubectl -n devops get cm devops-cli-config devops-cli-config-overrides -o yaml | grep -E 'first_token_timeout|FIRST_TOKEN_TIMEOUT'`

## 2. Documents

- [x] 2.1 Regenerate `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` and update `openspec/specs/ai-agent-stream-retry/spec.md`
  - Verification: `$ uv run devops docs check && openspec validate ai-agent-stream-retry --type spec`
