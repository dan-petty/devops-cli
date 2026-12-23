# Tasks

## 1. Behavior

- [x] 1.1 Replace the custom retry loop and `_request_timeout` import in `src/devops_cli/ai/models/gateway.py` with `GatewayRetryCapability(RetryOnModelErrors[Any])`
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/ai/models/test_gateway_call.py`
- [x] 1.2 Attach `gateway_retry_capability(model)` in all four `Agent(...)` constructors
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/ai/client/test_agent_factory.py tests/ai/client/test_roadmap_agent_run.py`
- [x] 1.3 Document and test the cascade `FallbackModel` decision
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/ai/models/test_gateway_call.py -k cascade_fallback_model_is_not_retried`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change
  - Verification: `$ uv run devops openspec archive 11111-gateway-retry-capability`
