# Tasks

## 1. Documents

- [x] 1.1 Update the manifest scenario command in `openspec/specs/repos-drift-alerts/spec.md` from `uv run devops ci --check --only k8s` to `uv run pre-commit run kube-linter --hook-stage manual --all-files`.
  - Verification: `$ ! git grep -n "devops ci" -- openspec/specs/repos-drift-alerts/spec.md && git grep -n "uv run pre-commit run kube-linter --hook-stage manual --all-files" -- openspec/specs/repos-drift-alerts/spec.md`
- [x] 1.2 Validate all OpenSpec specs and run `make lint`.
  - Verification: `$ uv run devops openspec validate --specs --strict && make lint`
