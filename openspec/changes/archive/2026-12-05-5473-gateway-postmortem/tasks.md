# Tasks

## 1. Documentation

- [x] 1.1 Write `docs/postmortems/2026-11-05-litellm-gateway-failures.md` with pinned queries, T10 tables, data gap, and `#8624` action item
  - Verification: `$ uv run devops scan secrets docs/postmortems/2026-11-05-litellm-gateway-failures.md`
- [x] 1.2 Add `docs/postmortems/*.md` to `.nav.yml` and link from `README.md`
  - Verification: `$ uv run devops docs site build --strict`

## 2. Checks

- [x] 2.1 Run docs tests, AGENTS reachability tests, and `make lint`
  - Verification: `$ uv run pytest tests/docs/ tests/invariants/test_agents_md.py -q && make lint`
