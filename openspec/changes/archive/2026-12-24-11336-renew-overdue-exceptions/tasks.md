# Tasks

## 1. Documents

- [x] 1.1 Renew the three rows with the new evidence and dates
  - Verification: `$ test "$(grep -c "The owner, 2026-12-24 | 2027-01-31 |$" SECURITY.md)" -eq 3`
- [x] 1.2 Keep the form of the exception table valid
  - Verification: `$ uv run pytest tests/invariants/test_agents_md.py`
