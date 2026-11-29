# Proposal: #5007

## Why
The Portkey AI gateway (`portkey`) has no active callers or routes while adding configuration, routing code, and `deploy-stack` manifest references. Manifest deletion in the homelab repository (`dan-petty/homelab#288`) removes the cluster deployment; `devops-cli` still carries the `portkey` provider, `ai.portkey_url`, three `llm/portkey/` paths in `MANIFESTS_BY_STACK["llm"]`, documentation references, and tests.

## What Changes
- Remove `CONST_AI_GATEWAY_PROVIDER_PORTKEY`, remove `"portkey"` from `CONST_AI_GATEWAY_PROVIDERS`, `CONST_AI_CASCADE_PROVIDERS`, and `CONST_AI_GATEWAY_URL_SETTINGS`, and add `"ai.portkey_url"` to `CONST_REMOVED_CONFIG_KEYS` in `src/devops_cli/config/constants.py`.
- Remove `portkey_url` from `AIConfig` (`src/devops_cli/config/settings.py`), `DEFAULT_PORTKEY_GATEWAY_URL` from `src/devops_cli/config/defaults.py`, and Portkey branches/references from `src/devops_cli/ai/gateway.py`, `src/devops_cli/ai/spend/pricing.py`, `src/devops_cli/ai/pydantic_ai_bridge.py`, `src/devops_cli/ai/rag/indexer.py`, and `src/devops_cli/commands/ai_gateway.py`.
- Remove the three `Path("llm", "portkey", ...)` entries from `MANIFESTS_BY_STACK["llm"]` in `src/devops_cli/commands/k8s/stack_lifecycle.py`.
- Update `config.example.yaml`, `docs/SERVICE_PATTERNS.md`, generated docs (`uv run devops docs generate`), `openspec/specs/ai-gateway-routing/spec.md`, MCP tool snapshots, and unit/CLI tests.

## Capabilities
- `ai-gateway-routing`: Remove the `portkey` gateway provider, `ai.portkey_url` setting, and Portkey `MANIFESTS_BY_STACK` paths while rejecting `ai.portkey_url` via `CONST_REMOVED_CONFIG_KEYS`.

## Impact
- Workstations with `ai.portkey_url` in `config.yaml` will fail settings load with `devops config unset ai.portkey_url` (owner step after merge).
- Coordinates merge with `dan-petty/homelab#288`, which deletes `k8s/llm/portkey/` manifests.

## Feasibility
Confirmed via codebase search across `src/`, `tests/`, `docs/`, `config.example.yaml`, and `openspec/specs/`.

## Existing Tool Considered
Not applicable (`chore`, removal only; LiteLLM already serves every gateway route, and `unknown_keys.py` already formats `CONST_REMOVED_CONFIG_KEYS` errors without new code).
