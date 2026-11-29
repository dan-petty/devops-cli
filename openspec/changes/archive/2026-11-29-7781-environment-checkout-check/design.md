# Design

## Decisions

- Remove `_inspect_infra_checkout`, `_finalize_infra_tree`, `EnvironmentTree.checkout`/`branch`, and the `write` parameter across `resolve_environment` and its callers cleanly, returning `trees[0]` directly as before `#7678`.
- Keep tests in `tests/k8s/test_environment.py` verifying that `resolve_environment` and `devops k8s push-secrets` succeed with zero `git` calls, zero stderr warnings, and no `ConfigurationError` when an `infra.repos` checkout is dirty or behind upstream.

## Rejected alternatives

- Accepting `write: bool = False` as an ignored no-op parameter on `resolve_environment` and keeping `write=...` plumbing in 7 command modules leaves dead code (`prune-unused` / caller confusion) when no caller inspects git state.
