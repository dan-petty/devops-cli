# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/k8s/test_k8s_catalog.py` for product SLOs, tree overrides, Source column, and empty both-roots warning
  - Verification: `$ uv run devops ci fail-to-pass --base origin/main`
- [x] 1.2 Implement two-root SLO loading, `source` field/column, and both-roots empty warning
  - Verification: `$ uv run pytest tests/k8s/test_k8s_catalog.py -q`

## 2. Documents

- [x] 2.1 Update `HELP.k8s.catalog`, `k8s/README.md`, regenerate CLI docs, and pass OpenSpec and CI checks
  - Verification: `$ uv run devops docs generate && uv run devops openspec check`
