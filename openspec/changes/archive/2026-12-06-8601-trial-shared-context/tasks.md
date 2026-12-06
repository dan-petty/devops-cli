# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/commands/test_argo_trial.py` verifying single `resolve_context` resolution for `start_trial` and `end_trial`, explicit flag precedence, kubeconfig fallback, and helper passthrough without resolution.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_argo_trial.py`
- [x] 1.2 Resolve `context` once in `start_trial` and `end_trial` in `src/devops_cli/argo/trial.py` and pass it to Namespace and Application calls.
  - Verification: `$ uv run pytest -n 0 -q tests/commands/test_argo_trial.py tests/argo/ tests/k8s/test_k8s_context_resolution.py`

## 2. Documents

- [x] 2.1 Update `argo-cd-trial` OpenSpec requirements and run `make lint` and strict OpenSpec validation.
  - Verification: `$ make lint && uv run devops openspec validate --all --strict`
