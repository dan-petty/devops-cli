# Proposal: #4595

## Why

A person on a workstation cannot read the state of the roadmap Service in one command. Grafana, `kubectl logs` and `devops roadmap explain` each show one part of the health, budgets, items, claims and runs. The read-only API of #4586 holds this state, and #4589 adds the run records (#4595).

## What Changes

- Add `devops roadmap service status|items|item|runs|budgets`. Each subcommand reads one route of the API and prints a table, or with `--json` the JSON body of the route. The client decodes each answer with the response model of the route. `status` reads `/api/v1/roadmap/health`.
- Add the setting `service.api.url`. With no value, a read forwards a free loopback port to Service `devops/roadmap-service` with `kubectl port-forward` and stops the forward at its end.
- Add the managed credential `service.api.cli_token` with the keyring entry `roadmap_api_token_cli`, which `devops k8s push-secrets` already makes. The push table row of `ROADMAP_API_TOKEN_CLI` names the credential.
- `--dry-run` prints the method, the URL and the header names of the requests, and sends no request.
- Add one read-only MCP tool for each subcommand to `CONST_MCP_EXPOSURE_TABLE`.
- Regenerate the command, setting, variable and MCP tool documents.
- These are new commands, a new setting and a new credential, so the change carries a spec delta.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `roadmap-service-cli`: the `devops roadmap service` reads, their address, token, dry run and MCP tools.

## Impact

- New source: `src/devops_cli/commands/roadmap_service.py`, `src/devops_cli/roadmap/service_client.py`.
- Changed source: the command group, settings, credentials, constants, messages, the push table and the dry-run form of the port-forward call. The routes and the Service read the API prefix from one constant.
- No new dependency, manifest or Secret key.
- The MCP read tools work where the CLI works. Deployment `mcp-server` holds no token of the API, and this change does not give it one.

## Feasibility

- The routes are on `origin/main` in `src/devops_cli/server/routes/roadmap_api.py`: `health`, `repos`, `repos/{owner}/{name}/items`, `repos/{owner}/{name}/items/{number}`, `claims`, `budgets`, `runs` and `runs/{run_id}`. No route has the path `status`.
- `devops k8s push-secrets` writes the keyring entry `roadmap_api_token_cli` as the token `cli` of `DEVOPS_CLI_SERVICE_API_TOKENS` (`src/devops_cli/k8s/cluster_secrets.py`, `k8s/README.md`, "Cluster Secrets").
- `forward_service` (`src/devops_cli/k8s/service_probe.py`) forwards a Service through the process seam and waits for one GET that answers 200. The OpenAPI document of the API needs no token (`src/devops_cli/server/service.py`, `openapi_url`), so it is that path.
- The offline tests drive the commands with the HTTP, process and keyring fakes. No test reads a deployed Service.

## Existing Tool Considered

httpx2 through `devops_cli.http.entry.http_client`, the response models of the routes and `kubectl port-forward` through `forward_service` cover the transport. The alternatives check of 2026-12-14 found no tool that gives the five reads, the keyring credential, the port-forward fallback, the dry run and the MCP tools. Its search found OpenAPI client and MCP generators, and each builds a second client or tool set outside the project entry point. Written cost of the build: about 200,000 tokens and 3 hours, about 10,000 tokens a month to keep and about 30,000 tokens to fix. Internal code deleted: none.
