# Design

## Decisions
- Remove `_get_llm_chat_target` and `_get_llm_embedding_target` imports from `tests/ai/test_ai_plans_configured_urls.py` and verify target resolution through the public `plan_ai_chat` and `plan_ai_analyze_path` functions.
- Pass `"gateway health status"` as `context` in `test_gateway_and_qdrant_plans_emit_placeholders_when_unset` to satisfy `build_jev_request` (`src/devops_cli/ai/jev_ask.py:164`).
- Update the `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment in `src/devops_cli/config/constants.py:3943` from `33` ADRs / `9675` tokens to `32` ADRs / `9230` tokens while keeping the cap `10700`.

## Rejected alternatives
- Raising `_PRIVATE_IMPORT_CEILING` in `tests/gate/tree_checks/source_tree.py:503`: rejected because lowering a quality threshold violates AGENTS.md rule 5, and `tests/ai/test_ai_plans_configured_urls.py:13-14` already calls public `plan_ai_*` wrappers for the same targets.
- Raising or lowering `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` (`src/devops_cli/config/constants.py:3945`): rejected because `10700 - 9230 = 1470` already exceeds the required `1000`-token margin in `tests/roadmap/test_roadmap_adr.py:660`.
