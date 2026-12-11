# Proposal: #9405

## Why
`devops ai spend reconcile-openrouter` exits 1 on each day on which the group `deepseek-v4.1-flash` carries much traffic, also when no model is out of band. The gateway records that group at an upper-bound price, so the gateway total is above the billed total on purpose. The model band is one-sided for an upper-bound price (#9244), but the total check stayed two-sided. On 2026-12-10 the totals were 17.43% apart and the Job failed.

## What Changes
The check compares the gateway spend of each model with its billed `usage`. A model with an upper-bound price fails only when the gateway records less than the billed cost by more than `max(0.01 USD, 5%)`. A model with an exact price fails on both sides. A model that only the gateway records, or that only OpenRouter bills, fails. The Prometheus query groups by `model`. The text and JSON output show the gateway spend of each model.

## Capabilities
Modified: `openrouter-spend-reconcile`, requirements "Gateway spend of the day", "Prometheus retry", the two daily-reconciliation requirements and "Per-model cost report and band check in OpenRouter reconcile". Added: "The gateway check is one-sided for an upper-bound price".

## Impact
The CronJob `openrouter-reconcile` no longer fails for the intended upper-bound excess. The guard of #6165 stays for each model. The JSON output has two new fields for each model: `gateway_usd` and `gateway_within_band`. `within_tolerance` now means that each model passes the gateway check. The total difference is still shown.

## Feasibility
Confirmed against the numbers of the issue for 2026-12-10: the gateway total 6.2678 USD against 5.3376 USD billed fails the old total check at 17.43%. Per model, the upper-bound group is above its billed cost (1.9050 against 0.8174) and the exact-price group is 3.5% below (4.3628 against 4.5202), so both pass the new check.

## Existing Tool Considered
No open tool compares LiteLLM gateway spend with OpenRouter Activity. The change uses the existing Prometheus and OpenRouter clients. Cost: about 20,000 tokens and 1 hour.
