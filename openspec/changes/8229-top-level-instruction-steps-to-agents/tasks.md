# Tasks

## 1. Behavior

- [x] 1.1 Add the failing test that the person-only line of `AGENTS.md` and of the written `AGENTS.md` gives each command step to an agent with a review, and that `SECURITY.md` names the commands
  - Verification: `$ uv run devops ci test tests/invariants/test_agents_md.py`
- [x] 1.2 Write the section "Agent Steps" of `SECURITY.md`, the person-only line of `AGENTS.md` and the short form in `src/devops_cli/templates/AGENTS.md.j2`
  - Verification: `$ uv run devops ci test tests/invariants/test_agents_md.py tests/commands/test_instruction_generator.py`

## 2. Documents

- [x] 2.1 Use the same words in `SECURITY.md`, `CONTRIBUTING.md`, `README.md`, `CONTEXT.md`, `ARCHITECTURE.md`, `.github/project-template.json` and `.github/workflows/pr-checks.yml`
  - Verification: `$ uv run devops docs generate --check`

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
