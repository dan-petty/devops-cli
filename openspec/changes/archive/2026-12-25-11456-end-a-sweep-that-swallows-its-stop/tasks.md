# Tasks

## 1. The end of a `sigterm_raises` block (behavior)

- [x] 1.1 Write the failing tests: a stop that a serializer changes, a stop that the block catches, and the agent phase of the stage Job.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_attempt_kill.py tests/roadmap/stage/test_roadmap_stage_agent_phase.py`
- [x] 1.2 Keep that SIGTERM came, end the block with `AttemptKilled`, add `raise_if_killed`, and give the class of a stage kill outside the block.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_attempt_kill.py tests/roadmap/stage/test_roadmap_stage_agent_phase.py tests/roadmap/stage/test_roadmap_stage_prepare_ends.py`

## 2. The rows of a sweep (behavior)

- [x] 2.1 Write the failing test: a real SIGTERM in a serializer of a row of `devops roadmap sweep`, and a row that catches the stop.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_sweep_sigterm.py`
- [x] 2.2 Call `raise_if_killed` at the end of each row in `run_due_jobs` and of each part in `keep_going`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_sweep_sigterm.py tests/roadmap/test_roadmap_sweep.py tests/roadmap/test_roadmap_sweep_sigterm.py tests/roadmap/test_roadmap_run_failure_ledger.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
