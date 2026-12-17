# Tasks

## 1. Read the Service API from the CLI

Kind: behavior. Reads: `src/devops_cli/server/routes/roadmap_api.py`, `src/devops_cli/k8s/service_probe.py`, `src/devops_cli/http/entry.py`. Changes: `tests/commands/test_roadmap_service.py`, `src/devops_cli/commands/roadmap_service.py`, `src/devops_cli/roadmap/service_client.py`, `src/devops_cli/commands/roadmap.py`, `src/devops_cli/config/`, `src/devops_cli/lang/en/`, `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/k8s/service_probe.py`, `src/devops_cli/server/`.

- [x] 1.1 Write failing tests of the subcommands, their output, address, token, dry run and MCP tools with the HTTP, process and keyring fakes.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_service.py`
- [x] 1.2 Add the setting `service.api.url`, the credential `service.api.cli_token` and the client of the read API.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_service.py tests/security/test_config_declarations.py tests/k8s/test_cluster_secret_push.py`
- [x] 1.3 Add the `service` command group and the five MCP read tools.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_service.py tests/invariants/test_dry_run_class_ratchet.py tests/ai/mcp`

## 2. Documents

Kind: documents. Changes: the generated documents of the commands, settings, variables and MCP tools.

- [x] 2.1 Regenerate the documents with `devops docs generate`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that ships this change is live, run `uv run devops roadmap service status --json` against the deployed Service, no later than the end of the run record retention of 30 days. The check passes when the command exits 0 and prints the JSON body of the health route. Post the result in one comment on #4595 with the marker `<!-- devops-roadmap-agent-result -->`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
