# Tasks

## 1. Update docs and delete stale config-copy test

- [x] 1.1 Update `docs/CLUSTER.md` and `k8s/README.md` to state that `push-secrets` generates `searxng_metrics_password` and always creates `research/searxng-metrics-auth` while keeping the optional pod reference (#6805).
  - Verification: `$ git grep -n -F 'The push generates \`SEARXNG_SECRET\` and \`searxng_metrics_password\` and prints neither value.' -- docs/CLUSTER.md`
- [x] 1.2 Delete `tests/invariants/test_k8s_searxng.py` and update `docs/TESTING.md`.
  - Verification: `$ git ls-files tests/invariants/test_k8s_searxng.py`

## 2. Archive spec delta and verify checks

- [x] 2.1 Update `stack-credential-sync` spec, archive change, and run `openspec validate --all --strict`, `rumdl check`, `uv run devops docs check`, and `pytest`.
  - Verification: `$ unset VIRTUAL_ENV && uv run devops docs check && uv run devops openspec validate --all --strict`
