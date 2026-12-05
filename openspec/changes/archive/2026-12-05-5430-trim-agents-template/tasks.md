# Tasks

## 1. Behavior

- [x] 1.1 Add failing worst-case size and excluded-phrase invariant test in `tests/invariants/test_agents_md.py`
  - Verification: `$ uv run pytest tests/invariants/test_agents_md.py -q`
- [x] 1.2 Trim `src/devops_cli/templates/AGENTS.md.j2` rules and person paragraph below `CONST_AGENTS_MD_MAX_CHARS`
  - Verification: `$ uv run pytest tests/invariants/test_agents_md.py tests/commands/test_instruction_generator.py -q`

## 2. Checks

- [x] 2.1 Verify lint and OpenSpec validation pass
  - Verification: `$ make lint`
