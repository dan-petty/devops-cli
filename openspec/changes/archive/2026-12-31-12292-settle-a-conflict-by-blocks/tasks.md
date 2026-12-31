# Tasks

- [x] 1. Test a conflict of one line in a file of 5,000 lines, each reply that does not fit, a deleted side, a binary file and a failed call
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_rebase.py`
- [x] 2. Give the model the merged text with numbered blocks, and put the text of its blocks into the file
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_rebase.py tests/roadmap/steps/test_roadmap_step_fix_conflict.py`
- [x] 3. Give the cause of a stop in the reason of the round
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_fix_conflict.py tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py tests/roadmap/implement/test_roadmap_implement_phases.py`

## Workflow follow-up

- Pending an agent: 14 days after the release, count the results of the `fix_conflict` Jobs in Loki and post in one comment on #12292 how many settled the conflict. The count before the change is 18 of 29.
