# Tasks

## 1. Documentation and ADRs

- [x] 1.1 Write `docs/adr/0058-github-app-token-sets-and-write-guards.md` with MADR 4 front matter and verified `body-hash`, supersede ADR 0015, regenerate `docs/adr/README.md`, and update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py`
- [x] 1.2 Move active citations of ADR 0015 in `src/` and `tests/` to ADR 0058 and add ADR 0058 invariant assertions in `tests/invariants/test_adr_records.py`
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py`

## 2. Verification

- [x] 2.1 Verify docs and static checks
  - Verification: `$ uv run devops docs check && make lint`
