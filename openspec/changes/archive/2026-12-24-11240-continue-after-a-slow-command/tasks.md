# Tasks

## 1. The commands that do not start

- [x] 1.1 Add the tests of one command and of each command that does not start, which fail on the base with the error of the live job, and add `fail_timed_out_calls`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py -k "not_start or never_start" -q`
- [x] 1.2 Add the tests of a different error of the workspace, which fail on the base, and end the run with a reason and a class
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/stage/test_roadmap_stage_agent_phase.py -k workspace -q`

## 2. Documents

- [x] 2.1 Write the failed call in the documents and the knowledge base
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: 7 days after the release, count the failed tool calls with `error_class="timeout"` of the agent jobs in Loki, and check that no job ended with `exceeded its grace period`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
