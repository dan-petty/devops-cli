# Design

## Decisions

- Set `model_info.id` to the `api_base` host service name in both `_embedding_route` (`src/devops_cli/k8s/gpu_thresholds.py`) and `_process_deployment_block` (`src/devops_cli/ai/gateway_render.py`) for Ollama embedding deployments (`model: ollama/...` and `mode: embedding`).
- Update the "Local savings by backend server: USD per hour" panel expression in `k8s/devops/dashboards/ai-spend.json` to label `backend` from `model_id` instead of `litellm_model_name` when `api_base` is empty.

## Rejected alternatives

- Keep falling back to `litellm_model_name`: Both embedding deployments share `qwen3-embedding:0.6b` and still merge into one bar.
- Modify tracked environment gateway config in this repository: The tracked config moved to `dan-petty/homelab` (`dan-petty/homelab#304`).
