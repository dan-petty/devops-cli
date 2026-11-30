# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of a requirement name span and of a command in a quoted source line, with a refusal for a wrong command in each form.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_command_citations.py`
- [x] 1.2 Leave requirement names out of the command spans and end a command between two backticks at the second backtick.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_command_citations.py`
- [x] 1.3 Run the stage golden set before and after the change and compare the counts of each gate.
  - Verification: `$ uv run devops roadmap eval stage --replay`

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
