# Tasks

## 1. Study and Documentation

- [x] 1.1 Write failing offline study verification tests
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync pytest tests/docs/test_service_mentions_reviews_study.py -q`
- [x] 1.2 Author `docs/roadmap/service-mentions-and-reviews.md` and link it from `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync pytest tests/docs/test_service_mentions_reviews_study.py tests/invariants/test_agents_md.py -q`

## 2. Docs and Site Validation

- [x] 2.1 Validate docs checks, OpenSpec, and Zensical site build
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops ci --only docs,openspec && env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops docs site build`
