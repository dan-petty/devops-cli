# Tasks

## 1. Behavior

- [x] 1.1 Add failing `duplicate-number` case to `tests/docs/test_docs_adr_records.py` (#8939)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 0 tests/docs/test_docs_adr_records.py`
- [x] 1.2 Count ADR numbers with `collections.Counter` in `record_problems` to report duplicate numbers
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 0 tests/docs/test_docs_adr_records.py tests/invariants/test_adr_records.py`

## 2. Documents

- [x] 2.1 Document the same-number rule in `docs/adr/README.md` and archive `adr-records` spec delta
  - Verification: `$ grep -n "same number" docs/adr/README.md && openspec validate --specs --strict && UV_COMPILE_BYTECODE=0 make lint`
