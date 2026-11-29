# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests verifying `ai.portkey_url` is absent from `AIConfig`, present in `CONST_REMOVED_CONFIG_KEYS`, refused on config load with `devops config unset ai.portkey_url`, and absent from `CONST_AI_GATEWAY_PROVIDERS`, `CONST_AI_CASCADE_PROVIDERS`, `CONST_AI_GATEWAY_URL_SETTINGS`, `MANIFESTS_BY_STACK`, and `CONST_AI_GATEWAY_PROVIDER_PORTKEY`
  - Verification: `$ uv run pytest tests/config/test_unknown_config_keys.py tests/ai/test_pydantic_ai_profiles_and_providers.py tests/commands/k8s/test_k8s.py`
- [x] 1.2 Remove Portkey settings, constants, defaults, routing branches, and `MANIFESTS_BY_STACK["llm"]` Portkey paths across `src/devops_cli/`
  - Verification: `$ uv run pytest tests/config/ tests/ai/ tests/commands/k8s/test_k8s.py`

## 2. Documents

- [x] 2.1 Remove Portkey from `config.example.yaml` and `docs/SERVICE_PATTERNS.md`, regenerate CLI/settings/MCP docs with `uv run devops docs generate`, update MCP snapshot, and verify `uv run devops ci` gates
  - Verification: `$ uv run devops docs generate && uv run devops ci --check --only docs,k8s,test-tree,openspec,lint,format,typecheck,constructs,startup-imports,uv-check,security`
