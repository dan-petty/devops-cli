# Tasks

## 1. The option and the client

Kind: behavior. Changes: `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_writes.py`, `src/devops_cli/roadmap/brain_contract.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_notes.py`.

- [x] 1.1 Write the tests of an entry, a waiting note, each mark, an endpoint with no such argument, and the repository of a call.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_notes.py` (the tests fail before task 1.2)
- [x] 1.2 Add `--owner-scope` to `devops brain feedback`, send `owner_scope` with the repository of the command, and name the argument that an older endpoint does not know.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_notes.py tests/commands/test_brain_endpoint_writes.py tests/commands/test_brain_commands.py`

## 2. The documents

Kind: docs. Changes: `.agents/skills/project-brain/SKILL.md`, the snapshot of the tool listing, generated references.

- [x] 2.1 Say when a mark needs the option, and regenerate the references and the snapshot.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pytest -n 0 tests/ai/mcp/test_mcp_tool_listing.py`
