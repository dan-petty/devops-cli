# Design

## Decisions

- **Resolve the key in the judge, as the other judges do.** `GatewayReviewJudge.__init__` reads `load_settings()` already (for `settings.ai` and the token budget). It also reads `get_ai_api_key(settings)` there and keeps the value, and `_built` passes it as `api_key`. This is the pattern of `build_consolidate_models` and `GatewayIntakeModel`, so one reader holds the rule that the key comes from the environment or the keyring.
- **Keep the constructor signature.** The tests and `review_phases.agent_phase` call `GatewayReviewJudge(ai, client=..., budget=...)` or `GatewayReviewJudge()`. A new optional `api_key` argument would let a test pass a key, but the settings reader already gives the test a key through `DEVOPS_CLI_AI_API_KEY`, so no new argument is added.
- **Test at the factory seam.** The test sets a client override (`set_llm_client_override`) that records the factory call, builds a judge with no client, calls `judge`, and asserts the recorded `api_key`. This doubles only the process edge (the model client), as `docs/TESTING.md` asks.

## Rejected alternatives

- **Pass `settings=` to `get_llm_client`.** `_resolve_api_key` would then resolve the key itself, but the call also passes `config`, and the two sources of truth (the settings and the task config) could differ. The explicit key of `get_ai_api_key` is the pattern of the sibling judges.
- **Make `_resolve_api_key` fall back to the settings when it gets a `config` and no key.** This changes the factory for every caller, including the ones that pass a `config` on purpose with no key (a gateway that is not the configured one, #2480). The key goes only to the configured gateway, so the fix stays at the one caller that forgot it.
- **Set the key in the pod template.** The container already holds the key. The defect is in the code that reads it.
