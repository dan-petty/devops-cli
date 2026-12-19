# Proposal: #10759

## Why
The revert rule of the `alternatives` trial on `local/qwen3.8:27b` (#10683) has three limits: the grade, the window and the share of runs with no structured reply. A cluster run on 2026-12-19 ended `refused` with the reason `no_facts`: the reply named a tool whose facts no tool read (`src/devops_cli/roadmap/alternatives.py`). That is a model-behavior failure, and no limit of the rule covers it.

## What Changes
- The comment of the task `alternatives` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` adds a fourth limit: revert to DeepSeek if more than 5% of the runs end `refused` with the reason `no_facts`.

## Capabilities
No capability changes. The change edits a comment.

## Impact
No setting, model or window changes. The files stay equal outside the credentials.

## Feasibility
`uv run pytest tests/k8s/test_k8s_configmap.py -q` passes with the new comment on 2026-12-19.

## Existing Tool Considered
No new code. The grade report (`devops roadmap eval grades --by-model`) already lists the failure classes.
