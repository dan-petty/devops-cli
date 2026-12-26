# Tasks

## 1. The store and the accept step

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_proposals.py`, `tests/roadmap/test_brain_tombstones.py`, `tests/roadmap/test_brain_store.py`, `tests/roadmap/test_brain_proposals.py`.

- [x] 1.1 Write the tests of an entry, a pending note, another client, the same note again, the order, the curator proposals and mode `plan`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_tombstones.py` (the tests fail before task 1.2)
- [x] 1.2 Take back the pending texts in `propose`, end the entry in `write_entries`, and decide the tombstones first.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_tombstones.py tests/roadmap/test_brain_store.py tests/roadmap/test_brain_proposals.py tests/roadmap/test_brain_verdicts.py`

## 2. The command and the log

Kind: behavior. Changes: `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/tools.py`, `src/devops_cli/roadmap/job_result.py`, `tests/commands/test_brain_commands.py`, `tests/commands/test_roadmap_brain.py`.

- [x] 2.1 Take the op in `devops brain feedback` and in the tool, and write the lines of the project brain to stderr.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_commands.py tests/commands/test_roadmap_brain.py tests/ai/mcp/test_mcp_tool_listing.py`

## 3. The documents

Kind: docs. Changes: `SECURITY.md`, `CONTEXT.md`, `.agents/skills/project-brain/SKILL.md`, generated references.

- [x] 3.1 Say what a tombstone does and who can send one.
  - Verification: `$ uv run devops docs check`
