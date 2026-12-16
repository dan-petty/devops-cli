# Proposal: the review judge sends the AI API key to the gateway (#10239)

## Why

Issue #10239 reports that no model verdict of the step `review` reaches a pull request. Over 7 days, Loki holds 41 `job=review` result lines: 30 of kind `plan` end `result=failed class=provider infra=true`, and none has `source=model`. The `agent` container of a review pod fails with "The LLM gateway requires an API key, but no API key is configured (HTTP 401)", although the container holds `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key`. The defect blocks #5521 (the live proof of the review unit) and #6275 (the precision measure on 30 delivery pull requests).

The cause is one call. `GatewayReviewJudge._built` (`src/devops_cli/roadmap/steps/review_judge.py:92-97`) calls `get_llm_client(task=_TASK, config=config)`. With a `config`, no `settings` and no `api_key`, `_resolve_api_key` (`src/devops_cli/ai/client/factory.py:71-79`) returns `getattr(cfg, "api_key", None)`. An `AIConfig` has no `api_key`, so the client sends no key. The other roadmap judges pass the key that `get_ai_api_key(settings)` resolves (`src/devops_cli/roadmap/consolidate_judge.py:428-431`, `src/devops_cli/roadmap/intake/intake_model.py:284-288`).

## What Changes

- `GatewayReviewJudge` resolves the key with `get_ai_api_key(load_settings())` and passes it as `api_key` to `get_llm_client`. A caller that passes its own `client` sends no request, so the key matters only for the client that the judge builds.
- A new test builds the judge with no client, sets `DEVOPS_CLI_AI_API_KEY`, and reads the key that reaches the client factory. The test fails on the base, where the factory gets no key.
- The change is observable (a model call of a cluster job succeeds or fails), so it carries a spec delta in `roadmap-pr-review`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-pr-review`: a new requirement says that the judge sends the AI API key of the configuration to the gateway.

## Impact

- `src/devops_cli/roadmap/steps/review_judge.py`, `tests/roadmap/steps/test_roadmap_step_review_judge.py`.
- No setting, no command, no manifest and no dependency changes.
- After the release, the review pods call the model, so the cost of the `review` task starts to count (a pull request gets at most one model call a head, `roadmap.review.token_budget` caps it).

## Feasibility

The premise is confirmed against the live system and the code. `kubectl -n devops logs review-10223-... -c agent` shows `"result": "failed"`, and the `publish` container logs "The model call failed: The LLM gateway requires an API key, but no API key is configured (HTTP 401)". `kubectl -n devops get pod review-10223-... -o json` lists `DEVOPS_CLI_AI_API_KEY` in the `agent` container, from Secret `devops-jobs-llm-key`. The call chain `agent_phase` (`review_phases.py:468`) to `GatewayReviewJudge()` to `get_llm_client(task, config=config)` holds no key. The comparison with `consolidate_judge.build_consolidate_models` shows the pattern that works.

## Existing Tool Considered

No outside tool applies: the defect is one missing argument in our own call. The change deletes no code and adds about 5 lines. The cost is about 15k tokens and one hour.
