# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the request body and of the ladder tier
  - Verification: `$ uv run devops ci test tests/ai/client/test_ai_task_implement.py`
- [x] 1.2 Send the effort of the task from the Claude group model and give a tier the implement settings
  - Verification: `$ uv run devops ci test tests/ai/test_pydantic_ai_profiles_and_providers.py`

## 2. Configuration and documents

- [x] 2.1 Set the effort in the Service config, copy it to the sandbox ConfigMap and update `docs/CLUSTER.md`
  - Verification: `$ uv run devops ci --check --only k8s,docs`
