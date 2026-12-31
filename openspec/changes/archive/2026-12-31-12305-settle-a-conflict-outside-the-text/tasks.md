# Tasks

- [x] 1. Test a conflict that is not in the text, a side that the model takes, the diff algorithm, CRLF and other bytes, and the cause of a second bad reply
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_rebase.py`
- [x] 2. Give the model one block for a conflict that is not in the text, and let it take a side of a block
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_rebase.py tests/roadmap/steps/test_roadmap_step_fix_conflict.py tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py`
- [x] 3. Stop at a conflict type whose index stages do not hold the two sides, and read each file name as plain text
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_rebase.py`
- [x] 4. Stage only the files of a rule that stay
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_rebase.py -k rule_that_main_deleted`

## Workflow follow-up

- Pending an agent: 14 days after the release, count the results of the `fix_conflict` Jobs in Loki and post in one comment on #12292 how many settled the conflict. The count before #12297 is 18 of 29.
