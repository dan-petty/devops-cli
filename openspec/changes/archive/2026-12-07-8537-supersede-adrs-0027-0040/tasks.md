# Tasks

## 1. Behavior

- [x] 1.1 Add failing census test cases for ADR 0060 in `tests/roadmap/test_roadmap_adr.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_adr.py -k "image-updater or dependabot or renovate"`
- [x] 1.2 Add `docs/adr/0060-self-hosted-renovate-updates-each-pin-in-its-manifest.md`, supersede ADRs `0027` and `0040`, move citations in `CONTRIBUTING.md`, `docs/CLUSTER.md`, and `docs/SERVICE_PATTERNS.md`, and update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_adr.py`

## 2. Documents

- [x] 2.1 Set `status: accepted` + computed `body-hash`, run `devops docs generate`, validate OpenSpec, and run `make lint`
  - Verification: `$ npm exec --offline -- openspec validate --all --strict && make lint`
