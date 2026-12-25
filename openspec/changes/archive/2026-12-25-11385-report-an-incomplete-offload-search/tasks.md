# Tasks

## 1. The limit of a harness search (#11385)

Kind: behavior.

- [x] 1.1 Write the tests of a tree past the limit, of a tree of exactly the limit and of a missing folder, for each search.
  - Verification: `$ uv run pytest -n 4 tests/ai/harness/test_harness_slots.py`
- [x] 1.2 Report the status `incomplete` with the limit, and exit 1 in `src/devops_cli/commands/ai_harness.py`.
  - Verification: `$ uv run pytest -n 4 tests/ai/harness/test_harness_slots.py`

## 2. Documents

- [x] 2.1 Regenerate the command and MCP references, and the snapshot of the MCP tool listing, which holds the description of `ai_harness_offload`.
  - Verification: `$ uv run devops docs check`

- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
