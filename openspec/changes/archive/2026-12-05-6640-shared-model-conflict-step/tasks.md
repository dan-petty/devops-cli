## 1. Shared model conflict step (behavior)
- [x] 1.1 Write failing unit tests in `tests/roadmap/phases/test_roadmap_phase_rebase.py` for rule-before-model ordering, `ConflictSide` + `plan_scope` delivery, credential stripping, and unsettled `conflict` stops.
  Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_rebase.py`
- [x] 1.2 Add `roadmap_resolve_conflict.md` and shared model conflict resolution in `src/devops_cli/roadmap/phases/rebase.py`.
  Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_rebase.py`

## 2. Phase wiring and verification (behavior)
- [x] 2.1 Write failing phase tests in `tests/roadmap/steps/test_roadmap_step_fix_conflict.py`, `tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py`, and `tests/roadmap/implement/test_roadmap_implement_phases.py` proving source-conflict settlement, `conflict` failure class on unsettled stops, and zero push.
  Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_fix_conflict.py tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py tests/roadmap/implement/test_roadmap_implement_phases.py`
- [x] 2.2 Wire `fix_conflict_phases.py`, `fix_checks_phases.py`, and `implement_phases.py` to the shared conflict step and run `ruff`, `mypy`, `ty`, and `openspec-validate`.
  Verification: `$ uv run ruff check && uv run mypy --strict src/devops_cli/roadmap/phases/rebase.py src/devops_cli/roadmap/steps/fix_conflict_phases.py src/devops_cli/roadmap/steps/fix_checks_phases.py src/devops_cli/roadmap/implement/implement_phases.py && uv run pre-commit run openspec-validate --all-files --hook-stage manual`

Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
