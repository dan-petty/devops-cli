# Design

## Decisions
- **Remove stale spec requirements instead of wiring dead code**: Both `_parse_and_validate_scheme` and `can_transition` have no callers in `src/`. Remove their requirements via `REMOVED Requirements` deltas in `configured-service-urls` and `review-finding-state` rather than adding unused callers.
- **Keep `ResourceInformer` watch/models and `ResourceSubscriptionManager.notify`**: `src/devops_cli/ai/mcp/server.py` still calls `subscriptions.notify(...)`. Delete `subscribe`, `_subscribers`, and the informer cache/read helpers (`get_state`, `get_cached_resources`, `_update_cache`, `_cache`, `_synced`).
- **Delete `src/devops_cli/ai/agents/models.py` or empty class cleanly**: Remove `AgentResponse` (and unused module) alongside `AgentRetries` and `AgentStepNode`.
- **Keep deferred items separate**: `#6492` (`commands/pr.py`) and `#6493` (#4849 items) remain out of scope.

## Rejected alternatives
- **Add `vulture` as a CI gate**: Rejected by ADR 0004; `uvx vulture src` runs manually for evidence only.
- **Retain test-only wrappers**: Rejected because test-only public/private APIs distort coverage and API surface.
