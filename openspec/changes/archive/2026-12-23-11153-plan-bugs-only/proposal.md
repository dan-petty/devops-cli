# Proposal: #11153

## Why
The owner decided on 2026-12-23 that the plan and implement jobs of the Service take bug items only (#11153). The Service config still takes security items. A trial of Claude Sonnet 5.6 follows, and the alert `ClaudeSpendDailyHigh` does not see the spend of that model.

## What Changes
- Both ConfigMaps name `type=bug` and no other type in `roadmap.stage.filter` and `roadmap.implement.filter`.
- `ClaudeSpendDailyHigh` sums the spend of Sonnet 5.5 and Sonnet 5.6. The threshold stays 15 USD a day.
- `CONST_AI_GATEWAY_HOSTED_MODELS` holds the two names of Sonnet 5.6, so the spend ledger does not count a call with no server name as local.
- SECURITY.md rule 13 names the new group.

## Capabilities
- Modified: `ai-spend-alerts`, `roadmap-service-deployment`, `roadmap-implement-job/selection`.

## Impact
- No job changes its model, so the change does not wait for the gateway group (dan-petty/homelab#2087).
- An open item with another type gets no plan and no implement job. `devops roadmap explain` names the reason.
- The change fits one pull request.

## Existing Tool Considered
The settings `roadmap.*.filter`, the LiteLLM gateway and Prometheus cover the change. No code path is added, and no internal code is deleted.
