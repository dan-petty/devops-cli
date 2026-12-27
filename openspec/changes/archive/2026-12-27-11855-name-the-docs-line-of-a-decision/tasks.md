# Tasks

## 1. A client names the docs line of its decision

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_status.py`. Changes: `src/devops_cli/roadmap/brain_durable.py`, `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/roadmap/brain_writes.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/lang/en/help.py`, `tests/roadmap/test_brain_records.py`, `tests/roadmap/test_brain_store.py`, `tests/commands/test_brain_commands.py`, `tests/commands/test_brain_endpoint_commands.py`, `tests/commands/test_brain_endpoint_writes.py`, `tests/commands/test_brain_memory_push.py`, `tests/commands/test_brain_notes.py`.

- [x] 1.1 Add the tests of the op `record`: the write, the known record, the refusals in `propose` and in the accept step, the link form, the gate and the plan. Then add the op.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_records.py tests/roadmap/test_brain_store.py`
- [x] 1.2 Add `--recorded-in` and `--owner-scope` to `devops brain update`, and the argument to the call of the endpoint. One test runs a push, the record, the status and a second push over the endpoint.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_push.py tests/commands/test_brain_notes.py`
- [x] 1.3 Print the claim mark in the plain output.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_commands.py`

- [x] 1.4 Check the form of the link in the writer and in each read of `recorded_in`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_records.py tests/commands/test_brain_endpoint_commands.py`

## 2. The routine names the command

Kind: other. Reads: `src/devops_cli/commands/brain.py`. Changes: `docs/ROUTINE_TASKS.md`, `.agents/skills/project-brain/SKILL.md` and its two copies, the generated pages.

- [x] 2.1 Name the command in step 10 and in the commands of Cadence F, and in the skill. Generate the command and tool pages.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release with the change runs on the workstation and in the cluster, run step 10 of Cadence F for one recorded claim and post the two numbers of `unrecorded_decisions` in one comment on #11855. It passes when the second number is 1 lower.
