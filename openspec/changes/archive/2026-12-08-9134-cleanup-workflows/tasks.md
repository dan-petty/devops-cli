# Tasks

## 1. Workflows and Tests

- [x] 1.1 Remove `pr-title.yml`, `incident-drill.yml`, `defect-pr-hardening-audit.yml`, and `changed-tests` jobs from `ci.yml`, and restrict/throttle `service-image-test.yml`, `devcontainer-image.yml`, `image-rescan.yml`, and `release-merge.yml`
  - Verification: `$ actionlint && uv run zizmor --offline .github/`
- [x] 1.2 Update `tests/roadmap/implement/test_roadmap_implement_title_sync.py` to read scopes from `.copier-answers.yml`
  - Verification: `$ uv run pytest tests/invariants/ tests/roadmap/implement/test_roadmap_implement_title_sync.py tests/release/test_release_merge_pick.py -q`

## 2. Documents and Specs

- [x] 2.1 Update `CONTEXT.md`, `CONTRIBUTING.md`, `RELEASE_CYCLE.md`, `docs/SDLC.md`, `src/devops_cli/release/merge_candidate.py`, and living specs
  - Verification: `$ uv run devops docs check`
