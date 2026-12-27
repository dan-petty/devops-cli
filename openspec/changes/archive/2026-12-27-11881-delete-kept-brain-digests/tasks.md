# Tasks

## 1. The cleanup

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_pull.py`, `src/devops_cli/commands/brain_memory.py`, `src/devops_cli/config/defaults.py`, `tests/commands/test_brain_memory_pull.py`, `tests/commands/test_mcp_serve_stdio_and_sse.py`.

- [x] 1.1 Write the tests of an old and a new kept digest, a link to a file and to a folder, a folder, a digest that cannot be deleted, a missing URL, an outage and a start of the server.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_pull.py tests/commands/test_mcp_serve_stdio_and_sse.py -k "kept or link or cannot or outage or no_url"`
- [x] 1.2 Use the two rules of the digest folders for `digest-*.json`, and delete the old ones at each start of the stdio server.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_memory_pull.py tests/commands/test_mcp_serve_stdio_and_sse.py`

## 2. The documents

Kind: docs. Changes: `SECURITY.md`, `docs/CLUSTER.md`, `docs/DEVCONTAINER_USAGE.md`.

- [x] 2.1 State the retention after a purge, and in an outage after 7 days with no renewal.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
