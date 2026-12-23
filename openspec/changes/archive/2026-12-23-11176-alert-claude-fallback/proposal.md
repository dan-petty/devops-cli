# Proposal: #11176

## Why
The LLM gateway sends a failed Claude call to DeepSeek and answers HTTP 200, and no alert reports it (#11176). When the Anthropic credit ended on 2026-12-01, DeepSeek answered 1,143 calls that asked for Claude Sonnet, over 6 hours, and no alert told of it. A comparison of the two models in that time was not valid.

## What Changes
- The warning `ClaudeAnsweredByFallback` in the rule group `ai-spend`: more than 15 calls of a Claude model answered by another model in 1 hour, for one HTTP status.
- A runbook row in `k8s/README.md` with a first step for each status.

## Capabilities
- Modified: `ai-spend-alerts`.

## Impact
- One new alert rule. No code changes.
- The change fits one pull request.

## Existing Tool Considered
LiteLLM counts the fallbacks, and Prometheus evaluates the rule. No code is added, and no internal code is deleted.
