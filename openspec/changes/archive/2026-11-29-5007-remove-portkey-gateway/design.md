# Design

## Decisions
- Remove `"portkey"` from `CONST_AI_GATEWAY_PROVIDERS`, `CONST_AI_CASCADE_PROVIDERS` (leaving `("litellm", "ollama")`), and `CONST_AI_GATEWAY_URL_SETTINGS` in the same commit as deleting `AIConfig.portkey_url` so `cascade` model resolution never requests the removed `portkey_url` attribute.
- Register `"ai.portkey_url"` in `CONST_REMOVED_CONFIG_KEYS` so `src/devops_cli/config/unknown_keys.py` reports the removal release and `devops config unset ai.portkey_url` when a workstation config still contains `ai.portkey_url`.
- Remove the three `Path("llm", "portkey", ...)` manifest entries from `MANIFESTS_BY_STACK["llm"]` in `src/devops_cli/commands/k8s/stack_lifecycle.py`, matching `dan-petty/homelab#288`.
- Delete `tests/ai/test_ai_gateway_portkey.py`, remove Portkey assertions/cases from shared AI/config/k8s tests, update `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`, and regenerate `docs/CONFIGURATION.md`, `docs/MCP_TOOLS.md`, and `docs/commands/ai.md` with `uv run devops docs generate`.
- Update `openspec/specs/ai-gateway-routing/spec.md` (`MODIFIED Requirements`) so the live spec references only `ai.gateway_url`. Historical changelog, archive, and illustrative `roadmap-refine` wait-parser example references remain untouched.

## Rejected alternatives
- **Removing `portkey_url` first and `CONST_AI_CASCADE_PROVIDERS` in a follow-up PR**: rejected because removing `portkey_url` without removing `"portkey"` from `CONST_AI_CASCADE_PROVIDERS` breaks `cascade` resolution immediately.
- **Keeping `CONST_AI_GATEWAY_PROVIDER_PORTKEY` as a deprecated alias**: rejected because `#5007` requires removing dead Portkey code across `src/` rather than carrying unused branches.
