# Tasks

## 1. Behavior

- [x] 1.1 Record in ADR 0071 `Status History` that item 2 (area verdict in the brain digest) is not built
  - Verification: `$ git diff docs/adr/0071-the-check-reads-a-brain-digest-through-two-cache-tiers.md`
- [x] 1.2 Remove the unused `check_area` parameter from `run_improve` and update tests
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/roadmap/test_brain_weekly.py`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change
  - Verification: `$ uv run devops openspec archive 11169-remove-unused-check-area`
