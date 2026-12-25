# Tasks

## 1. An MCP client accepts the answer of the endpoint

Kind: behavior. Changes: `src/devops_cli/ai/mcp/remote.py`, `tests/ai/mcp/test_mcp_http.py`.

- [x] 1.1 Write `test_an_mcp_client_accepts_the_answer_of_each_brain_tool`.
  - Verification: `$ uv run pytest -n 0 tests/ai/mcp/test_mcp_http.py` (the test fails before task 1.2 with `'result' is a required property`)
- [x] 1.2 Remove the output schema of the tools of the brain role.
  - Verification: `$ uv run pytest -n 0 tests/ai/mcp/test_mcp_http.py`

## 2. The client and its failure table

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_contract.py`, `src/devops_cli/roadmap/brain_client.py`, `src/devops_cli/ai/mcp/brain_endpoint.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/exceptions/roadmap.py`, `src/devops_cli/telemetry/instruments.py`, `tests/roadmap/test_brain_client.py`, `tests/support/fakes/brain_endpoint.py`, `tests/conftest.py`.

- [x] 2.1 Write the fake endpoint, which is the real app behind the web fake, and one test for each row of the failure table, for the token, for the URL and for the contract.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_client.py` (the import fails before task 2.2)
- [x] 2.2 Add the setting, the contract module, the client, its errors and its counter.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_client.py`

## 3. The four reads and the visibility guard

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_remote.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/ai/rag/ingest.py`, `tests/commands/test_brain_endpoint_commands.py`, `tests/roadmap/test_brain_service.py`.

- [x] 3.1 Write one test for each row of the visibility table on `search`, `show`, `list` and `digest`, for the merge, for the outage, for `not configured`, for the dry run and for the stdio tool.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_endpoint_commands.py` (the tests fail before task 3.2)
- [x] 3.2 Add the reads and the guard, and pick the endpoint in the commands.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_brain_endpoint_commands.py tests/commands/test_brain_commands.py tests/roadmap/test_brain_service.py`

## 4. The documents

Kind: documents. Changes: `.agents/skills/project-brain/SKILL.md` and its copies, `SECURITY.md`, `CONTEXT.md`, `docs/CLUSTER.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/ERRORS.md`, `docs/TELEMETRY.md`.

- [x] 4.1 Tell where a workstation reads, what each failure gives and which entries a session gets. Generate the reference pages.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release of this change runs in Deployment `brain-mcp`, call one tool with a port-forward to Service `brain-mcp` (`DEVOPS_CLI_ROADMAP_BRAIN_URL=http://127.0.0.1:<port>/brain/mcp uv run devops brain search "brain endpoint" --json`), and post the tier and the number of records on the item.
- Pending a person: after that check, run `devops config set roadmap.brain.url https://brain.example.com/brain/mcp` once on each workstation, with the host of the HTTPRoute. Only a person edits the user `config.yaml`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
