# Design

## Decisions

- **HTTP client.** The client uses `devops_cli.http.entry.http_client` with `SERVICE_READ_RETRY`. The egress check, the read retry and the test seam `install_transport` apply. A configured URL has the level `PRIVATE`, as other configured cluster services have, and a port-forward has the level `LOOPBACK`.
- **Answers.** The client validates each answer with the response model of the route (`model_validate_json`). `--json` prints the body that the Service gave, so it drops no field of a newer Service.
- **`status`.** The subcommand reads the `health` route. It is the one route that gives the state of the Service as a whole.
- **Address.** `service.api.url`, else `forward_service` on a port that the kernel chooses, else an error that names `service.api.url`. The client has no default URL. `service_base_url` refuses a value that is no HTTP URL.
- **Liveness of the forward.** `forward_service` waits for `/api/v1/roadmap/openapi.json`, which needs no token. So a run with no configured URL sends one GET more than the read, and that GET carries no credential. `/healthz` answers 503 while the Service is unhealthy, which is when a person reads its state.
- **Token.** The credential `service.api.cli_token` resolves through the provider chain. A read with no value ends before it opens a forward. The push table row of the token names the credential, so `devops config set service.api.cli_token --generate` takes the generator of that row.
- **Repository.** `items` and `item` take `--repo`, else the origin of the checkout, as `roadmap explain` does. `runs` lists all repositories unless `--repo` names one.
- **Pages.** A list subcommand prints one page. It takes `--limit` and `--cursor` and prints the cursor of the next page.
- **Dry run.** The output lists the requests as a run sends them. With no URL it lists the port-forward, the liveness GET and the read, with a placeholder for the port. It reads no keyring.

## Rejected alternatives

- A raw httpx client. It skips the egress check of the one entry point, `src/devops_cli/http/entry.py`.
- A client that a generator makes from the OpenAPI document. It adds a generator and a second model set beside `src/devops_cli/server/routes/roadmap_api.py`.
- A new port-forward helper, or the daemon of `src/devops_cli/k8s/port_forward_daemon.py`. `forward_service` (`src/devops_cli/k8s/service_probe.py`) already forwards one Service for one block and stops it on an error.
- `get_keyring_secret("cli")`. No push row writes a key with the name `cli`: the row writes `roadmap_api_token_cli`.
- `find_available_port` of `src/devops_cli/sandbox/ports.py`. It gives the first free port from 10000, so two commands at one time take one port.
- The OpenAPI tool generator of FastMCP. It builds a second tool set outside `CONST_MCP_EXPOSURE_TABLE`.
- A shared client with `devops roadmap follow`. `follow` reads no route of the Service API (`src/devops_cli/roadmap/follow.py`).
