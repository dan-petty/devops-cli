# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `model_info.id` on Ollama embedding deployments and `model_id` fallback on the savings panel
  - Verification: `$ uv run pytest tests/ai/test_ai_gateway_render.py -k embedding_model_info_id -q && uv run devops ci --check --only k8s`
- [x] 1.2 Set `model_info.id` on rendered Ollama embedding deployments and switch the panel fallback to `model_id`
  - Verification: `$ uv run pytest tests/ai/test_ai_gateway_render.py tests/k8s/test_gpu_thresholds.py tests/prometheus/test_dashboard_queries.py -k "ai-spend" && uv run devops ci --check --only k8s`

## 2. Documents

- [x] 2.1 Update OpenSpec deltas for `ai-gateway-routing` and `ai-spend-pricing`
  - Verification: `$ uv run devops ci --check --only openspec`
