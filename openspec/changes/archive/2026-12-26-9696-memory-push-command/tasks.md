# Tasks

## 1. The reader of the notes

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_memory.py`, `src/devops_cli/roadmap/brain_store.py`, `tests/roadmap/test_brain_memory.py`.

- [x] 1.1 Write the tests of the two readers, the sources, the kind, the scope, the dates, the security list, and the identifier and rev that the server gives.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_memory.py`
- [x] 1.2 Read the notes of the main checkout as proposals, and hold back each note that has no usable form.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_memory.py`

## 2. The push and its command

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_memory_push.py`, `src/devops_cli/commands/brain_memory.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_durable.py`, `src/devops_cli/roadmap/brain_remote.py`, `src/devops_cli/roadmap/brain_writes.py`, `src/devops_cli/roadmap/brain_contract.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/exceptions/roadmap.py`, `tests/commands/test_brain_memory_push.py`, `tests/commands/test_brain_notes.py`.

- [x] 2.1 Write the tests of the push over the endpoint and the store: new, changed and deleted notes, the limit, the local gate, the quarantine, the failures, and the dry run.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_push.py`
- [x] 2.2 Give the harness in each row of the own ids, compare the notes with the rows, and send the difference.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_push.py tests/commands/test_brain_notes.py`

## 3. The origin in a dry run

Kind: behavior. Changes: `src/devops_cli/core/repo.py`, `tests/commands/test_brain_memory_push.py`.

- [x] 3.1 Write the test of the push with the global `--dry-run`, which fails with "no checkout with an origin".
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_push.py -k dry_run_as_json`
- [x] 3.2 Run the lookup of the origin as a local read.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_push.py -k dry_run_as_json`

## 4. The documents

Kind: docs. Changes: `SECURITY.md`, `CONTEXT.md`, `docs/CLUSTER.md`, `docs/ROUTINE_TASKS.md`, `.agents/skills/project-brain/SKILL.md` and its copies, generated references.

- [x] 4.1 State what leaves the workstation, the agent step, and the quarantine, and regenerate the references.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ cmp .agents/skills/project-brain/SKILL.md .claude/skills/project-brain/SKILL.md`
  - Verification: `$ cmp .agents/skills/project-brain/SKILL.md .kilocode/skills/project-brain/SKILL.md`

## Workflow follow-up

- The push at the start of the stdio server, its setting `roadmap.brain.memory_push` and the counts of `devops brain status` are one more item.
- Pending an agent: after the release is in `brain-mcp` and `brain-daily` is in mode `on`, back up the notes, run `uv run devops brain memory push --dry-run`, read the plan, run `uv run devops brain memory push`, and post the counts on the item.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
