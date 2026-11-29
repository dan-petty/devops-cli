# Proposal: #7757

## Why
Three CI checks fail on `main` after colliding merges (#7757): `test_gateway_and_qdrant_plans_emit_placeholders_when_unset` calls `plan_ai_ask_jev` with no `context`, `test_ai_plans_configured_urls.py` imports two private helpers that push `tests/` past `_PRIVATE_IMPORT_CEILING`, and the `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment lists `33` in-force ADRs and `9675` tokens instead of `32` and `9230`.

## What Changes
- Pass a non-empty `context` string to `plan_ai_ask_jev` and replace the two private `_get_llm_*_target` imports with `plan_ai_analyze_path` in `tests/ai/test_ai_plans_configured_urls.py`.
- Update the `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment in `src/devops_cli/config/constants.py` to match the 32 in-force ADRs and 9230 tokens.
- This change updates only a test file and a constant comment, so no observable behavior changes and no spec delta is added. It fits in one pull request.

## Capabilities
None (test and comment fixes only).

## Impact
Restores green `Static Analysis` (`test-tree`) and `Tests & Coverage` (`shard 5 of 6`) on `main` and unblocks open pull requests.

## Feasibility
Confirmed against `origin/main` (`99d1f6ea7`): `uv run pytest -q tests/ai/test_ai_plans_configured_urls.py tests/roadmap/test_roadmap_adr.py` failed with 2 failures (`ValidationError` on empty `context`, and `(33, 9675, 1000) == (32, 9230, 1000)`), and `uv run devops ci --only test-tree` failed `source_tree.check_tests_hold_at_most_the_recorded_private_imports`.

## Existing Tool Considered
`pytest` and the existing `test-tree` gate check already verify all three conditions. No new tool or code is built, and no internal module is deleted.
