# Tasks

## 1. Behavior

- [x] 1.1 Add the failing tests: a merged pull request with the same path flags, a shared path alone does not, the 90-day window, and no close request
  - Verification: `$ uv run devops ci test tests/roadmap/intake/test_roadmap_intake_fixed_before.py`
- [x] 1.2 Add the reads, the entries, the path check, the flag and its record
  - Verification: `$ uv run devops ci test tests/roadmap/intake`
- [x] 1.3 Hold a flagged item for 7 days in the stage job
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_flag_hold.py`
- [x] 1.4 List the item in the inbox after the hold
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_inbox.py`

## 2. Documents

- [x] 2.1 Update the intake and inbox documents and regenerate the command documents
  - Verification: `$ uv run devops docs generate --check`

## Workflow follow-up

- An agent runs the live proof after the release: intake on the new items of 7 days and on a replay of 10 items closed as completed, with the result lines in a comment on #5509.
