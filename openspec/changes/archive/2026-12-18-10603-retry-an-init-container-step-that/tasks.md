# Tasks

## 1. Behavior

- [x] 1.1 Write a failing test for the retry expression of the two templates
  - Verification: `$ uv run pytest tests/k8s/test_retry_init_container.py`
- [x] 1.2 Read `lastRetry.message` in the expression of `roadmap-alternatives` and `roadmap-resolve`
  - Verification: `$ uv run pytest tests/k8s/test_retry_init_container.py`

## 2. Documents

- [x] 2.1 State the init container rule in the retry line of the guideline
  - Verification: `$ uv run devops docs check`
