# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/k8s/test_environment.py` asserting `resolve_environment` and `devops k8s push-secrets` succeed with no git calls and no error on dirty or behind `infra.repos` checkouts
  - Verification: `$ uv run devops ci test tests/k8s/test_environment.py`
- [x] 1.2 Remove the stale checkout inspection, `write` parameter plumbing, and `environment_checkout_*` error templates across `src/devops_cli/`
  - Verification: `$ uv run devops ci test tests/k8s/test_environment.py tests/k8s/ tests/commands/k8s/`

## 2. Checks

Kind: other.

- [x] 2.1 Verify OpenSpec, linting, formatting, types, docs, and CI checks pass
  - Verification: `$ uv run devops openspec check && uv run devops ci --check --only lint,format,typecheck,constructs,swallowed-failures,deps,docs`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
