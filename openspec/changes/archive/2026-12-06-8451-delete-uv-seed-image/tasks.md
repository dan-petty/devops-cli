# Tasks

## 1. Behavior

- [x] 1.1 Remove `uv-seed` stages and `/lock/stub` from `Dockerfile` while keeping `/lock/dev.txt`
  - Verification: `$ make lint`
- [x] 1.2 Remove `uv-seed-smoke` and `uv-seed` steps from `smoke.Dockerfile`, `.github/actions/image-smoke/action.yml`, and CI/release workflows
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor,hadolint && uv run devops openspec check`

## 2. Documents

- [x] 2.1 Remove active `uv-seed` descriptions from `RELEASE_CYCLE.md`, `docs/SDLC.md`, `docs/adr/0050-release-please-drafts-and-auto-merges-releases.md`, and OpenSpec specs
  - Verification: `$ uv run devops docs check && uv run devops openspec validate --all --strict`
