# Proposal: #7437

## Why
The GPU placement warnings `gpu_node_without_total` and `gpu_node_total_not_accepted` in `src/devops_cli/lang/en/messages.py` tell the operator to run `kubectl label node <node> nvidia.com/gpu.total-vram-gib=<N>Gi`. On the homelab, Node Feature Discovery (`nvidia-device-plugin` `NodeFeatureRule`) sets `nvidia.com/gpu.total-vram-gib` and overwrites hand-applied labels, whereas the durable fix for an unaccepted GPU total is updating the Ollama tier list in `llm/profiles/ollama-profiles.yaml`.

## What Changes
- Update `MESSAGES.k8s.gpu_node_without_total` and `MESSAGES.k8s.gpu_node_total_not_accepted` in `src/devops_cli/lang/en/messages.py` to direct operators to `llm/profiles/ollama-profiles.yaml` instead of `kubectl label node`.
- Update `tests/commands/k8s/test_k8s_gpu_placement.py` to verify that both warnings and every `gpu_node_*` attribute on `MESSAGES.k8s` name `llm/profiles/ollama-profiles.yaml` (where applicable) and contain no `kubectl label node`.

## Capabilities
- Introduces `k8s-gpu-placement-warnings` defining the operator guidance for unlabelled or unaccepted GPU nodes during `devops k8s deploy-stack`.

## Impact
- `devops k8s deploy-stack` stops recommending ephemeral manual `kubectl label node` commands that NFD overwrites.

## Feasibility
Confirmed in `src/devops_cli/lang/en/messages.py:929-936`, `src/devops_cli/k8s/gpu_placement.py:120-126`, and `tests/commands/k8s/test_k8s_gpu_placement.py:92-122`.

## Existing Tool Considered
No external tool rewrites the project's warning strings; updating the two message templates takes minimal effort and keeps warning formatting in `MESSAGES.k8s`.
