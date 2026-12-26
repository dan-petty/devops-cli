# Tasks

## 1. A write carries the fields of a note (#11734)

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_writes.py`, `src/devops_cli/roadmap/brain_contract.py`, `src/devops_cli/roadmap/brain_durable.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_notes.py`.

- [x] 1.1 Write the tests of the identity, of each field, of what is private, and of an endpoint of an older release.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_notes.py` (the import fails before task 1.2)
- [x] 1.2 Add the note to the request, the record and the tool call.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_notes.py tests/roadmap/test_brain_store.py tests/commands/test_brain_endpoint_writes.py`

## 2. A client lists its own ids (#11735)

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_durable.py`, `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/roadmap/brain_remote.py`, `src/devops_cli/commands/brain.py`, `tests/commands/test_brain_notes.py`.

- [x] 2.1 Write the tests of the rows, of the absent words, of another client, and of the other reads of a public session.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_notes.py` (the tests fail before task 2.2)
- [x] 2.2 Add `--own-ids`.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_notes.py tests/commands/test_brain_commands.py`

## 3. The documents

Kind: documents. Changes: `SECURITY.md`, `.agents/skills/project-brain/SKILL.md` and its copies, the generated reference pages.

- [x] 3.1 Tell what arrives as private and what the id list gives. Generate the reference pages.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release of this change runs in Deployment `brain-mcp`, run `uv run devops brain list --own-ids --json` in a checkout of a repository of `service.repos`, and post the number of rows on #11735.
