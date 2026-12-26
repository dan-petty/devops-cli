# Tasks

## 1. The write commands take the schema and the private mark

Kind: behavior. Changes: `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_contract.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_commands.py`, `tests/ai/mcp/__snapshots__/`.

- [x] 1.1 Write `test_a_write_command_takes_the_schema_of_the_record` and `test_a_private_source_reaches_the_gate_of_the_store`.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_commands.py` (both fail before task 1.2 with a usage error)
- [x] 1.2 Add the two options, pass the mark to the gate, and name the highest schema in the refusal.
  - Verification: `$ uv run pytest -n 3 tests/commands/test_brain_commands.py tests/ai/mcp`

## 2. The writes of a workstation

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_writes.py`, `src/devops_cli/roadmap/brain_client.py`, `src/devops_cli/exceptions/roadmap.py`, `src/devops_cli/commands/brain.py`, `tests/commands/test_brain_endpoint_writes.py`, `tests/support/fakes/brain_endpoint.py`, `tests/support/fakes/mcp_dispatcher.py`.

- [x] 2.1 Write one test for each row of the two tables of the design, for the dry run and for the older server.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_endpoint_writes.py` (the import fails before task 2.2)
- [x] 2.2 Add the module of the writes and the quarantine, and pick the endpoint in the commands.
  - Verification: `$ uv run pytest -n 3 tests/commands/test_brain_endpoint_writes.py tests/commands/test_brain_endpoint_commands.py tests/roadmap/test_brain_client.py`

## 3. The documents

Kind: documents. Changes: `.agents/skills/project-brain/SKILL.md` and its copies, `SECURITY.md`, `CONTEXT.md`, `docs/CLUSTER.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/ERRORS.md`, `docs/MCP_TOOLS.md`, `docs/commands/brain.md`.

- [x] 3.1 Tell where a write goes, when it is marked private and what the quarantine holds. Generate the reference pages.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release of this change runs in Deployment `brain-mcp`, list the tools of the endpoint (`uv run devops k8s mcp-server-check --target brain`) and check that `brain_add` takes `schema` and `private_source`. Make no write to the live brain for this check.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
