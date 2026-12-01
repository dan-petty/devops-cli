# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of an undeclared documents check that fails, passes or ends on a signal on the base, of a declared check, and of a branch that holds work.
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_base_checks.py`
- [x] 1.2 Run each undeclared documents check on the base before the first step and stop the item with `plan_defect` when it exits 1.
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_base_checks.py`
- [x] 1.3 Write the failing tests of a plan request in a repair turn, then end the repair rounds of a verification command on it.
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_base_checks.py`

## 2. Documents

- [x] 2.1 Edit `docs/ROADMAP_WORKFLOW.md` and `docs/roadmap/implement.md` to state the proof on the base and the end of the rounds.
  - Verification: `$ uv run devops ci docs`

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
