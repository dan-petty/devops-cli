# Design

## Decisions
- Update `session_transport.__doc__` and append a dated Status History line to ADR 0006 preserving `body-hash`.

## Rejected alternatives
- Rewrite the frozen body of ADR 0006: rejected by ADR immutability checks (`tests/invariants/test_adr_records.py`).
