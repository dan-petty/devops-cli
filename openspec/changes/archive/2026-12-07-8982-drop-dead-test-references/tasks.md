# Tasks

## 1. Behavior

- [x] 1.1 Register `mutation_skip` in `pyproject.toml`, mark the 34 live deselected tests/params, and replace all `--deselect=` entries with `"-m", "not mutation_skip"`
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest -n 0 --snapshot-warn-unused --collect-only -q -m mutation_skip`

## 2. Documents and Specs

- [x] 2.1 Remove the stale invariant file list and stage-gate sentence from `docs/TESTING.md`
  - Verification: `grep -c -e 'stage job refuses a plan that creates a test module' -e test_adr_records.py -e test_workflow_contracts.py docs/TESTING.md`
- [x] 2.2 Remove `openspec/specs/test-ratchets/` and update `openspec/specs/invariant-test-execution/spec.md`
  - Verification: `test ! -e openspec/specs/test-ratchets && UV_COMPILE_BYTECODE=0 uv run openspec validate --all --strict`
