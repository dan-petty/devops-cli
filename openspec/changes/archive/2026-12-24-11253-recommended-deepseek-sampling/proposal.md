# Proposal: #11253

## Why

The structured calls of the roadmap Service send `temperature: 0.1` and `top_p: 0.95`, the defaults of the code, to DeepSeek V4.1 Flash. The publisher of the model recommends 1.0 and 1.0. At the low temperature, the reasoning often has no end, and the reply runs to the limit of 64,000 tokens with no answer. After v0.422.5 added the cap and the second attempt (#10902), 3 review Jobs still failed in 1 hour on 2026-12-24.

## What Changes

- `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` set `ai.temperature: 1.0` and `ai.top_p: 1.0` beside `ai.model`.
- The tasks `alternatives` and `intake`, which run on the local model, set 0.1 and 0.95, so their trial does not change.
- Two tests resolve each task of both ConfigMaps and compare its sampling.
- The comments give the measured cause.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `deepseek-reasoning-budget`: a new requirement for the sampling, and a new reason for the cap.

## Impact

- Each structured call on DeepSeek uses the new values: refine, the review of refine, consolidate, the 2 reviews of a pull request, and each task that inherits `ai.model`.
- The agents of the stage, implement and investigation runs send no sampling, so they do not change.
- dan-petty/homelab#2152 sets the same values in the overrides of the cluster until a release holds this change.

## Feasibility

**Premise verdict:** holds

A replay of 10 captured review requests (5 pull requests, 2 reviewers) on 2026-12-24, directly at the gateway, changed only the sampling:

| Sampling | Replies | Cut at 64,000 tokens | Cost |
| --- | --- | --- | --- |
| 0.1 and 0.95 (live) | 30 | 12 | 0.328 USD |
| 1.0 and 1.0 | 30 | 0 | 0.182 USD |
| 1.0 and 1.0, effort `low` | 20 | 0 | 0.113 USD |

Two of the 10 requests were cut 3 of 3 times with the live values, so more attempts do not help them.

## Existing Tool Considered

The settings `ai.temperature`, `ai.top_p` and `ai.tasks.<task>` cover the need. The change builds no code.
