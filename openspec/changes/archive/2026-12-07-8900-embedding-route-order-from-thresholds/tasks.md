# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Add failing tests in `tests/k8s/test_gpu_thresholds.py` for `embedding_order: 2`, default `1`, and `embedding_order: 0` rejection
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_gpu_thresholds.py`
- [x] 1.2 Add `embedding_order` to `GpuThresholds`, pass it in `render_tier_manifests`, remove `_EMBEDDING_ONLY_ORDER`, and update the module docstring
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_gpu_thresholds.py`

## 2. Documents

Kind: other.

- [x] 2.1 Update `src/devops_cli/ai/knowledge_base/it_domains/tools/ollama.md` to name `embedding_order`
  - Verification: `$ uv run devops docs check`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
