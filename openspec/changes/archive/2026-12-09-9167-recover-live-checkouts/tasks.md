# Tasks

## 1. Behavior

- [x] 1.1 Write a failing test for a refine, intake and alternatives check-out with no Job and no pod
  - Verification: `$ uv run pytest tests/roadmap/test_checkout_recovery.py -k in_process`
- [x] 1.2 Free such a unit only after its deadline
  - Verification: `$ uv run pytest tests/roadmap/test_checkout_recovery.py tests/roadmap/stage/test_roadmap_stage_submit.py`

## 2. Documents

- [x] 2.1 Change the requirement of `roadmap-checkout-recovery` by a delta
  - Verification: `$ uv run devops openspec validate 9167-recover-live-checkouts`
