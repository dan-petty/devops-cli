# Tasks

## 1. Behavior

- [x] 1.1 Add one dated `Fact out of date` Status History line to ADR 0023
  - Verification: `$ uv run pytest tests/invariants/test_adr_records.py`

## 2. Documents

- [x] 2.1 Verify no accepted ADR claims a `brain-events` stream exists
  - Verification: `$ git grep -n brain-events docs/adr/`
