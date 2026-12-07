## ADDED Requirements

### Requirement: Each decision record has a unique number
`record_problems` SHALL count the files of each 4-digit record number with `collections.Counter` and SHALL report a problem line naming each conflicting file whenever two or more records share a number, so the invariant test refuses duplicate ADR numbers.

#### Scenario: Two records with the same number
- **WHEN** `record_problems` reads `0001-a.md` and `0001-b.md` sharing ADR number `0001`
- **THEN** it returns a problem line that names both `0001-a.md` and `0001-b.md` and `tests/docs/test_docs_adr_records.py` and `tests/invariants/test_adr_records.py` pass
