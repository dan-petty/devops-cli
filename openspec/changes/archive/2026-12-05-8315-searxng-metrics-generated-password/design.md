# Design

## Decisions

- **Fix documentation, spec, and delete config-copy test in one pull request**: Update `docs/CLUSTER.md`, `k8s/README.md`, `docs/TESTING.md`, and `openspec/specs/stack-credential-sync/spec.md`, and delete `tests/invariants/test_k8s_searxng.py` in one pull request because all hold the same stale pre-homelab#898 fact.
- **Verify via commands rather than prose assertions**: Use `git grep`, `openspec validate --strict`, `rumdl`, and `pytest` (`docs/TESTING.md:65`).

## Rejected alternatives

- **Updating literal values in `tests/invariants/test_k8s_searxng.py`**: Rejected because config-copy invariant tests drift on every homelab table change and duplicate behavior already covered in `tests/k8s/`.
