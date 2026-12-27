# Tasks

## 1. The limit and the record of a push

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_memory_push.py`, `src/devops_cli/roadmap/brain_push_runs.py`, `src/devops_cli/commands/brain_memory.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_memory_push.py`, `tests/roadmap/test_roadmap_limit_classes.py`.

- [x] 1.1 Write the tests of 30 notes with 2 seconds for each write, with and without the limit, and of the record after a finished, stopped, failed and killed push.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_push.py -k "limit or visible or finish or record or state"`
- [x] 1.2 Read the clock before each record, and keep the record in the state folder.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_push.py`

## 2. The start with the stdio server

Kind: behavior. Changes: `src/devops_cli/commands/mcp.py`, `src/devops_cli/roadmap/brain_push_runs.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/test_mcp_serve_stdio_and_sse.py`.

- [x] 2.1 Write the tests of the start: one in 15 minutes, none by default, none from the config of a clone, and a fault that stops no server.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_mcp_serve_stdio_and_sse.py`
- [x] 2.2 Start the detached push under the lock, and list it in the dry run of the server.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_mcp_serve_stdio_and_sse.py`

## 3. The status

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_status.py`, `src/devops_cli/roadmap/brain_durable.py`, `src/devops_cli/roadmap/brain_writes.py`, `src/devops_cli/commands/brain.py`, `tests/commands/test_brain_commands.py`, `tests/commands/test_brain_notes.py`, `tests/commands/test_brain_status_and_export.py`.

- [x] 3.1 Write the tests of the three lines, of an older endpoint, and of an outage.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_commands.py -k status`
- [x] 3.2 Give the kind and the mark in each row of the own ids, and print the counts.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_commands.py tests/commands/test_brain_notes.py tests/commands/test_brain_status_and_export.py`

## 4. The documents

Kind: docs. Changes: `SECURITY.md`, `docs/CLUSTER.md`, `docs/ROUTINE_TASKS.md`, `config.example.yaml`, `.agents/skills/project-brain/SKILL.md` and its copies, generated references.

- [x] 4.1 State what leaves the workstation when the setting is true, and regenerate the references.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ cmp .agents/skills/project-brain/SKILL.md .claude/skills/project-brain/SKILL.md`
  - Verification: `$ cmp .agents/skills/project-brain/SKILL.md .kilocode/skills/project-brain/SKILL.md`

## Workflow follow-up

- Pending a person: set `roadmap.brain.memory_push` to true in the user `config.yaml` after the first push of an agent (#9696).
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
