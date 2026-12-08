# Tasks

## 1. Behavior

- [x] 1.1 Measure live LiteLLM A2A security, policy, telemetry, and transport behavior in `litellm-a2a-lab` and tear down the namespace
  - Verification: `$ kubectl get namespace litellm-a2a-lab` returns `NotFound` after saving all probe outputs
- [x] 1.2 File GitHub issues or upstream comment links for every failed check

## 2. Documents

- [x] 2.1 Add `src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` and register it in `src/devops_cli/ai/knowledge_base/README.md`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs generate && UV_COMPILE_BYTECODE=0 uv run devops docs check`
- [x] 2.2 Run knowledge-base metadata, secret scan, and lint checks
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/test_kb.py tests/review/test_kb_manuals_metadata.py && UV_COMPILE_BYTECODE=0 uv run devops scan secrets src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md && UV_COMPILE_BYTECODE=0 make lint`
