# Tasks

- [x] Add fail-first tests in `tests/k8s/test_k8s_policy.py` for missing engine binaries, engine errors, passing rules, and failing rules.
- [x] Raise `KubernetesError` in `validate_k8s_policy` when the engine binary is missing or exits non-zero with no parsed rule results.
- [x] Archive the OpenSpec change creating `k8s-policy-validation`.
- [x] Run unit tests, fail-to-pass replay, ruff, and mypy.
