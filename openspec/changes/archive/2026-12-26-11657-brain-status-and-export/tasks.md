# Tasks

## 1. The status of the endpoint

Kind: behavior. Changes: `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_status.py`, `src/devops_cli/roadmap/brain_client.py`, `src/devops_cli/security/gitleaks.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_status_and_export.py`.

- [x] 1.1 Write the tests of `status`: no URL, the private rule file, the answer, the outage, the refused token and the dry run. No output holds the token.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_status_and_export.py`
- [x] 1.2 Add `brain status`, the call while the breaker is open, and the search for the private rule file.
  - Verification: `$ uv run devops brain status --help`

## 2. The export of the readable entries

Kind: behavior. Changes: `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_durable.py`, `tests/support/fakes/brain_endpoint.py`, `tests/commands/test_brain_status_and_export.py`, `tests/commands/test_brain_commands.py`, `tests/roadmap/test_brain_durable.py`.

- [x] 2.1 Write the tests of `export` over two pages, of a public and a private session, of an outage at page 2, and of the size of a page.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_status_and_export.py tests/roadmap/test_brain_durable.py`
- [x] 2.2 Add `brain export`, the field `record` and the size of a page.
  - Verification: `$ uv run devops brain export --help`

## 3. The documents

Kind: docs. Changes: `docs/CLUSTER.md`, `docs/commands/brain.md`, `docs/CLI_REFERENCE.md`, `.agents/skills/project-brain/SKILL.md`, `.claude/skills/project-brain/SKILL.md`, `.kilocode/skills/project-brain/SKILL.md`.

- [x] 3.1 Name both commands in the cluster document and in the skill, and generate the command reference.
  - Verification: `$ uv run devops docs generate --check`
