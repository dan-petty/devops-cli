# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for chart render retries, attempt bound, permanent failures, and `k8s lint` in `tests/k8s/test_image_pins.py`
  - Verification: `$ uv run pytest tests/k8s/test_image_pins.py -k "test_a_chart_render or test_k8s_lint_retries"`
- [x] 1.2 Implement bounded `tenacity` retries and transient failure matching in `src/devops_cli/k8s/image_pins.py`
  - Verification: `$ uv run pytest tests/k8s/test_image_pins.py tests/k8s/test_k8s_catalog.py tests/k8s/test_empty_environment_tree.py`

## 2. Documents

- [x] 2.1 Verify docs, OpenSpec validation, static checks, and `fail-to-pass`
  - Verification: `$ uv run devops docs check && uv run devops openspec check && uv run devops ci fail-to-pass --base origin/main`
