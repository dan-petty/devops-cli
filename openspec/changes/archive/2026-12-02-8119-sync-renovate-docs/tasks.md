# Tasks

## 1. Documentation and specification update

Kind: other.

- [x] 1.1 Update `docs/SDLC.md` and `openspec/specs/release-concurrency-and-renovate/spec.md` to reflect `dan-petty/infra//renovate/base` and duplicate-PR prevention rules
  - Verification: `$ uv run devops openspec check && uv run devops ci --check --only docs,lint,format` exits 0
