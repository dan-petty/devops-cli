# Tasks

## 1. Behavior

- [x] 1.1 Write failing test for `.github/labels.yml` scope derivation (excluding `ci`, `deps`, `docs`) and plan answer sources
  - Verification: `$ uv run pytest tests/github/onboard/test_onboard_baseline.py`
- [x] 1.2 Implement `labels_from_yaml`, template-scope exclusion in `derive_answers`, `answer_sources`, and `Template answers:` output in `render_report`
  - Verification: `$ uv run pytest tests/github/onboard/ && uv run devops ci fail-to-pass --base origin/main`

## 2. Documents

- [x] 2.1 Validate specs and checks
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,openspec`
