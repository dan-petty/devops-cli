# Design

## Decisions
- Match `api_provider=~"ollama_chat|ollama|hosted_vllm"` on `litellm_input_tokens_metric_total`, `litellm_output_tokens_metric_total`, and `litellm_deployment_total_requests_total` in all six local-savings panels of `k8s/devops/dashboards/ai-spend.json`.
- Map both `ollama` and `hosted_vllm` to `operation="embeddings"` with a single `label_replace(..., "operation", "embeddings", "api_provider", "ollama|hosted_vllm")` call so TEI and Ollama embeddings join the same `reference_price_usd_per_token` row (`qwen/qwen3-embedding-8b`).
- Preserve `litellm_deployment_total_requests_total` `api_base` backend host extraction for `Local savings by backend server: USD per hour`, so TEI services (for example `tei-embedding`) appear under their Kubernetes service host name alongside Ollama backends.
- Add a dedicated `hosted_vllm` test case group to `tests/fixtures/dashboard_queries/ai-spend.yaml` and assert in `tests/prometheus/test_dashboard_queries.py` that all six savings panels select and describe `hosted_vllm`.

## Rejected alternatives
- **Matching `api_provider=~"openai|huggingface"`**: rejected because LiteLLM emits `api_provider="hosted_vllm"` for OpenAI-compatible TEI endpoints when using `hosted_vllm/...`, whereas `openai` would match hosted OpenAI spend.
- **Adding a second chained `label_replace` per query**: rejected because regex alternation `ollama|hosted_vllm` in the existing `label_replace` call keeps the PromQL expressions shorter and identical in structure.
