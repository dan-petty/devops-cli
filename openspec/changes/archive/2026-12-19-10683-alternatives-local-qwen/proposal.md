# Proposal: #10683

## Why
The task `alternatives` runs on DeepSeek through OpenRouter, so its prompts, which hold issue text, leave the cluster and cost money. In the 7 days to 2026-12-19 the job had 258 attempts at 98.8% (Wilson lower bound 96.6%), and its p90 request was 31,245 tokens, 12% of the 262,144-token window. `devops roadmap eval grades --by-model` marks it a local candidate.

## What Changes
- `ai.tasks.alternatives` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` names `local/qwen3.8:27b` with `context_window: 262144`.
- The comment of the task states the revert rule.
- `docs/CLUSTER.md` lists `alternatives` with `intake` as a local task.

## Capabilities
No capability changes. The change moves the model of one job task, as `docs/ROADMAP_WORKFLOW.md` allows after a job grade of 80%.

## Impact
The prompts of `alternatives` stay in the cluster. About 258 runs a week go to the qwen tiers, which serve one request at a time and also serve `intake`. A first trial on 2026-11-16 failed: 11 of 20 runs ended with no structured reply (#5933).

## Feasibility
Checked with `devops roadmap eval grades --repo dan-petty/devops-cli --window 7d --by-model` on 2026-12-19: grade 90, p90 request 31,245 tokens. The tests `tests/k8s/test_k8s_configmap.py` load both files into settings and check that the sandbox file equals the base file without credentials.

## Existing Tool Considered
No new code. The change uses the task settings of the ConfigMap (#5903) and the grade report (#5176).
