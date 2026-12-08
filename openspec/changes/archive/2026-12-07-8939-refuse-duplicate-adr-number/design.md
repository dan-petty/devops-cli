# Design

## Decisions
- Use `collections.Counter` in `record_problems` over parsed `(name, adr)` pairs so any duplicate 4-digit ADR number emits one problem naming the colliding files (for example `0001-b.md: the number 0001 is also the number of 0001-a.md.`).
- Keep enforcement in `record_problems` so `tests/invariants/test_adr_records.py` fails without adding a new hook or CI job.

## Rejected alternatives
- Maintaining a lockfile or list of reserved numbers: rejected because it adds external state whereas `record_problems` already runs on every PR and `main`.
