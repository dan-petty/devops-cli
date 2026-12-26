# Tasks

## 1. Only a host of the run stops the host-key scan

Kind: behavior. Changes: `src/devops_cli/infra/host_keys.py`, `src/devops_cli/infra/plan.py`, `src/devops_cli/infra/apply.py`, `tests/infra/test_host_keys.py`, `docs/CLUSTER.md`.

- [x] 1.1 Write the tests: a host outside the run that refuses or times out, a host of the run that times out, and a plan and an apply with a limit.
  - Verification: `$ uv run pytest -n 0 tests/infra/test_host_keys.py` (3 tests fail before task 1.2)
- [x] 1.2 Give `write_known_hosts` the hosts of the run in `plan` and in `apply`.
  - Verification: `$ uv run pytest -n 4 tests/infra tests/commands/test_infra_plan.py tests/commands/test_infra_apply.py`
- [x] 1.3 Name the rule in `docs/CLUSTER.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, `devops infra plan dan-petty/homelab ansible/playbooks/14_gvisor.yaml --limit <one host>` on the workstation that is a cluster node writes a plan. Post the plan ID in one comment on #11572. After 1 failed retry the agent stops and comments the evidence.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
