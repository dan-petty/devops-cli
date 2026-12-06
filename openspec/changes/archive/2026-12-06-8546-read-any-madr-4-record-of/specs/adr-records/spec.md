## ADDED Requirements

### Requirement: The strict front matter refuses the forms of another repository
`AdrFrontMatter` SHALL refuse a key that it does not define, a `status` value that `AdrStatus` does not hold, a `decision-makers` value that is not a list, and a `date` that is not a full ISO date. `adr_of` SHALL raise `ValidationError` that names the file, and the invariant test SHALL report each record of `docs/adr/` that holds one of the forms.

#### Scenario: The seven forms of a MADR 4 record
- **WHEN** `AdrFrontMatter.model_validate` reads `decision-makers: Ann, Bob`, a key `tags`, `status: Accepted`, `date: 2025-01`, `status: superseded by ADR-0005`, the keys `parent` and `nav_order`, and `status: draft`
- **THEN** each raises `ValidationError`, and `uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py` exits 0

#### Scenario: A record of this repository that holds a form
- **WHEN** `record_problems` reads a record of `docs/adr/` whose front matter holds `status: Accepted`
- **THEN** it gives a problem line that names the file, and `uv run pytest -n 4 tests/invariants/test_adr_records.py` exits 0
