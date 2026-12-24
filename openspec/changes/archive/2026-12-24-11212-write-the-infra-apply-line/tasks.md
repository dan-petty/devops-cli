# Tasks

## 1. The command writes the result line to stderr

- [x] 1.1 Read the stderr of `infra-apply` in its tests, which then fail on the base, and wrap its phases
  - Verification: `$ uv run pytest tests/commands/test_roadmap_step_infra_apply.py -q`

## Workflow follow-up

- Pending an agent: after the first apply that the Service runs in phases, check that Loki holds one `infra_apply` line of the container `publish`.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
