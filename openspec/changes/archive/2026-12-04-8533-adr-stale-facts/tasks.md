# Tasks

## 1. Record the stale facts

Kind: other. Reads: `docs/adr/README.md`. Changes: the `Status History` of 15 records under `docs/adr/`.

- [x] 1.1 Add one dated line to the `Status History` of each of the 15 records, and add the section to ADR 0039.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py tests/invariants/test_adr_superseded_citations.py`
  - Verification: `$ uv run devops docs check`
