# Tasks

## 1. The loopback gateway proxy

Kind: behavior. Reads: `src/devops_cli/ai/client/openai.py`, `src/devops_cli/ai/client/network.py`, `src/devops_cli/http/entry.py`, `src/devops_cli/http/egress.py`, `src/devops_cli/core/validation.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/config/constants.py`, `tests/http/test_entry_contract.py`. Changes: `tests/ai/test_gateway_proxy.py`, `src/devops_cli/ai/gateway_proxy.py`, `src/devops_cli/config/constants.py`.

- [ ] 1.1 Write the failing tests first in `tests/ai/test_gateway_proxy.py`. Start a stub upstream `http.server.ThreadingHTTPServer` on `("127.0.0.1", 0)` that records the method, the path and the headers of each request, as `_Server` in `tests/http/test_entry_contract.py:59-70` does, and a proxy on port 0 whose gateway origin is that stub. Test that a `POST /v1/chat/completions` with no `Authorization` header arrives at the stub with `Authorization: Bearer <key>`; that one with `Authorization: Bearer client-value` arrives with only the key; that a request whose target is the absolute URI of another origin (`POST http://other.example/v1/chat/completions`) gets HTTP 400, sends nothing to the stub, and leaves no key value in the captured log records; that the captured log records of a forwarded request hold no key value and no client `Authorization` value; and that a listen host of `0.0.0.0` raises an error that names loopback and binds no socket. On the base, this file does not exist.
  - Verification: `$ uv run pytest -n 4 tests/ai/test_gateway_proxy.py` (fails before 1.2, passes after)
- [ ] 1.2 Write `src/devops_cli/ai/gateway_proxy.py`. Add `CONST_AI_GATEWAY_PROXY_HOST = "127.0.0.1"` and `CONST_AI_GATEWAY_PROXY_PORT = 4100` to `src/devops_cli/config/constants.py`. Serve with `http.server.ThreadingHTTPServer` bound to the loopback host only, and refuse a listen host that is not loopback with an error that names loopback (`is_loopback_host`, `src/devops_cli/core/validation.py:250`). Read the upstream origin from `ai.gateway_url` of the settings and refuse with HTTP 400 a request whose target is an absolute URI of another origin. Drop the `Authorization` header of the client request and add `Authorization: Bearer <key>` from `get_ai_api_key(settings)`. Forward with `devops_cli.http.entry.async_http_client` at the level of `configured_level()` (`src/devops_cli/http/egress.py:67`), so the ast-grep rule `net-raw-http-client` holds, and return the status, the headers and the body. Write one line at start and one line for each refused request, which names the origin and no header value; write no line for a forwarded request, because the Service reads a changed pod log as progress of the unit (`docs/CLUSTER.md:96`). Exit 0 on SIGTERM.
  - Verification: `$ uv run pytest -n 4 tests/ai/test_gateway_proxy.py`
  - Verification: `$ uv run ruff check src/devops_cli/ai/gateway_proxy.py tests/ai/test_gateway_proxy.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/gateway_proxy.py`

## 2. The AI client sends no key header to a loopback gateway

Kind: behavior. Reads: `src/devops_cli/ai/pydantic_ai_bridge.py`, `src/devops_cli/ai/providers/__init__.py`, `src/devops_cli/ai/client/openai.py`, `tests/ai/client/test_ai_client_credentials.py`, `tests/ai/client/test_gateway_caller_headers.py`. Changes: `tests/ai/client/test_ai_client_credentials.py`, `src/devops_cli/ai/providers/__init__.py`, `src/devops_cli/ai/pydantic_ai_bridge.py`.

- [ ] 2.1 Write the failing tests first in `tests/ai/client/test_ai_client_credentials.py`, in the style of `tests/ai/client/test_gateway_caller_headers.py` with the `WebFake` fixture and `serve_llm`. With `ai.gateway_url` at `http://127.0.0.1:4100/v1`, `ai.allow_private_network` true and no `DEVOPS_CLI_AI_API_KEY`, send one chat call through `LLMClient` and one call through an `Agent` whose model comes from `resolve_pydantic_ai_model`, and assert that no recorded request holds an `Authorization` header. Add the second case with `DEVOPS_CLI_AI_API_KEY` set and assert that each recorded request holds `Authorization: Bearer <key>`. On the base, the pydantic-ai case fails: the request holds `Authorization: Bearer api-key-not-set` (`src/devops_cli/ai/pydantic_ai_bridge.py:229`).
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_ai_client_credentials.py` (fails before 2.2, passes after)
- [ ] 2.2 Add a keyword argument to `create_pydantic_ai_provider` (`src/devops_cli/ai/providers/__init__.py:129`) that adds a second request hook beside `name_gateway_caller` (`src/devops_cli/ai/providers/__init__.py:183-191`): it removes the `Authorization` header of the request. `_resolve_remote_inferred_model` (`src/devops_cli/ai/pydantic_ai_bridge.py:222-240`) passes it when the gateway base URL host is loopback and no key is set, so a configured key and a gateway that is not loopback keep the header. Do not change `LLMClient` (`src/devops_cli/ai/client/openai.py:216` already omits the header with no key).
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_ai_client_credentials.py tests/ai/client/test_gateway_caller_headers.py`
  - Verification: `$ uv run ruff check src/devops_cli/ai/providers/__init__.py src/devops_cli/ai/pydantic_ai_bridge.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/providers/__init__.py src/devops_cli/ai/pydantic_ai_bridge.py`

## 3. The command devops ai gateway proxy

Kind: behavior. Reads: `src/devops_cli/commands/ai_gateway.py`, `src/devops_cli/ai/gateway_proxy.py`, `tests/commands/test_ai_model_gateway_dry_run.py`, `docs/CLI_REFERENCE.md`. Changes: `src/devops_cli/commands/ai_gateway.py`, `tests/commands/test_ai_gateway_proxy.py`, `tests/commands/test_ai_model_gateway_dry_run.py`, `docs/CLI_REFERENCE.md`.

- [ ] 3.1 Write the failing test first in `tests/commands/test_ai_gateway_proxy.py`. Run `devops ai gateway proxy --dry-run` with `CliRunner` and assert that it exits 0, prints the listen address `127.0.0.1:4100` and the gateway origin, and sends no request. Add the row `("ai gateway proxy", proxy_cmd, ["ai", "gateway", "proxy", "--dry-run"])` to the `NO_EXTERNAL_REQUEST_COMMANDS` table of `tests/commands/test_ai_model_gateway_dry_run.py:69`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_gateway_proxy.py tests/commands/test_ai_model_gateway_dry_run.py` (fails before 3.2, passes after)
- [ ] 3.2 Add the command `proxy` to the `ai gateway` group in `src/devops_cli/commands/ai_gateway.py` with `@dry_run_class("no-external-request")`: the dry run prints the listen address and the gateway origin, and the real run starts the proxy of `src/devops_cli/ai/gateway_proxy.py` and exits 0 on SIGTERM. Regenerate the CLI reference.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_gateway_proxy.py tests/commands/test_ai_model_gateway_dry_run.py`

## 4. The two WorkflowTemplates and the admission policy

Kind: manifests. Reads: `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`, `k8s/devops/configmap.yaml`, `docs/CLUSTER.md`. Changes: `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`.

- [ ] 4.1 Add one validation to `roadmap-service-jobs` in `k8s/devops/roadmap-service/admissionpolicy.yaml`, after the existing WorkflowTemplate agent rule at line 113 and not before it (`tests/k8s/test_devops_jobs_llm_key.py:118-122` picks the first validation that holds `object.kind != "WorkflowTemplate"`). The expression refuses a WorkflowTemplate named `roadmap-implement` or `roadmap-stage` whose template holds `DEVOPS_CLI_AI_API_KEY` in a container other than `gateway-proxy` in `container`, `initContainers` or `containerSet.containers`, or on `gateway-proxy` from a Secret other than `devops-jobs-llm-key`, key `api-key`. Its message names the container `gateway-proxy` and the Secret. Keep the other `roadmap-*` templates admitted.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 4.2 In `k8s/devops/workflowtemplate-roadmap-implement.yaml`, template `agent` (line 221): add the init container `gateway-proxy` with the runner image, `restartPolicy: Always`, `command: [devops]`, `args: [ai, gateway, proxy]`, the security context of the other containers, the `startupProbe` on TCP `127.0.0.1:4100`, the `config` volume read-only at `/config`, `DEVOPS_CLI_CONFIG`, `DEVOPS_CLI_CONFIG_OVERRIDE`, `DO_NOT_TRACK=1`, `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` key `api-key`, and the requests `50m`/`64Mi` and limits `250m`/`128Mi`. Remove the `DEVOPS_CLI_AI_API_KEY` entry of the `agent` container (line 272) and add `DEVOPS_CLI_AI_GATEWAY_URL=http://127.0.0.1:4100/v1` to it. Do the same in `k8s/devops/workflowtemplate-stage.yaml`, template `stage`: the sidecar is the first entry of the template `initContainers` (line 144), before `prepare`, and the `agent` container of the `containerSet` (line 247) loses the key (line 276) and gets the gateway URL. Keep the `agent` container name and its mounts, and write a comment that names the reason of the sidecar.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 5. The manifest tests

Kind: test-only edits. Reads: `tests/k8s/test_devops_jobs_llm_key.py`, `tests/k8s/test_k8s_cluster_job.py`, `k8s/devops/roadmap-service/admissionpolicy.yaml`. Changes: `tests/k8s/test_devops_jobs_llm_key.py`, `tests/k8s/test_k8s_cluster_job.py`.

- [ ] 5.1 Add `test_admission_policy_permits_the_model_key_only_on_the_gateway_proxy_sidecar` to `tests/k8s/test_devops_jobs_llm_key.py`. Select the new validation by a substring that only it holds (`gateway-proxy`), compile it with `celpy` as the other policy tests do, and assert that the rule admits `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml` and `k8s/devops/workflowtemplate-roadmap-alternatives.yaml`, and refuses a copy of the stage template with the key back on `agent` and a copy whose `gateway-proxy` reads the key from Secret `devops-cli`.
- [ ] 5.2 In `tests/k8s/test_k8s_cluster_job.py:510`, move the key assertion from `_secrets("agent")` to the `gateway-proxy` init container of the `agent` template and assert that the `agent` container reads no Secret key. In `tests/k8s/test_devops_jobs_llm_key.py`, assert that the `gateway-proxy` container of the `agent` template of `roadmap-implement` and `roadmap-stage` reads `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` and that the `agent` container reads none.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py tests/k8s/test_k8s_cluster_job.py`
  - Verification: `$ uv run ruff check tests/k8s/test_devops_jobs_llm_key.py tests/k8s/test_k8s_cluster_job.py`

## 6. The documents

Kind: documents. Reads: `SECURITY.md`, `docs/CLUSTER.md`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`. Changes: `SECURITY.md`, `docs/CLUSTER.md`.

- [ ] 6.1 Update `SECURITY.md`: the paragraph at line 56 and the rule 6 row at line 152. State that the `agent` container of WorkflowTemplates `roadmap-implement` and `roadmap-stage` holds no model key, that the key sits in the `gateway-proxy` init container of the same pod and no process of `agent` holds it, and that a model command can still call `http://127.0.0.1:4100` and use the key against the gateway (ADR 0061). Remove the sentence that a command of `agent` reads the key from `/proc/1/environ` of the Argo executor and the sentence that names #10353 as the hardening of those two templates. Keep the row for the runner Job of CronJob `devops-cli-runner`.
- [ ] 6.2 Update `docs/CLUSTER.md`: the stage template bullet (line 106) and the implement template bullet. Name the init container `gateway-proxy` with `restartPolicy: Always`, the key on it, `DEVOPS_CLI_AI_GATEWAY_URL` on `agent`, the requests and limits of the sidecar and the new pod sums and READY counts (`2/2` for `roadmap-implement`, `3/3` for `roadmap-stage`), and drop the sentence that a command of `agent` reads the model key from `/proc/1/environ`. Write the prose in ASD-STE100.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ ! git grep -n "read the key from \`/proc/1/environ\` of the Argo executor" SECURITY.md docs/CLUSTER.md`

## 7. Integration checks

Kind: other. Reads: `openspec/changes/10353-hide-the-model-key-of-argo/.openspec.yaml`. Changes: none.

- [ ] 7.1 Run the targeted tests.
  - Verification: `$ uv run pytest -n 4 tests/ai/test_gateway_proxy.py tests/commands/test_ai_gateway_proxy.py tests/ai/client/test_ai_client_credentials.py tests/k8s/test_devops_jobs_llm_key.py tests/k8s/test_k8s_cluster_job.py`
- [ ] 7.2 Prove that the documents, the manifests and the change folder are valid.
  - Verification (regression guard): `$ uv run devops docs check && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files && uv run devops openspec validate 10353-hide-the-model-key-of-argo --strict`

## Workflow follow-up

- The other 7 `roadmap-*` WorkflowTemplates that read `DEVOPS_CLI_AI_API_KEY` on a container (`roadmap-alternatives`, `roadmap-brain`, `roadmap-docs`, `roadmap-intake` with 2 templates, `roadmap-resolve`, `roadmap-split`, `roadmap-usage-errors`) keep the exposure: the issue names only `roadmap-implement` and `roadmap-stage`. No open issue names them in the snapshot of 2026-12-17.
- The runner Job of CronJob `devops-cli-runner` keeps the key on the `agent` container, whose process 1 is `tini`.
- Archive the change with `uv run devops openspec archive 10353-hide-the-model-key-of-argo` after every task is ticked and the checks pass.
- Pending an agent: after Application `devops` has synced the release that holds this change, run `kubectl apply --dry-run=server -f k8s/devops/workflowtemplate-stage.yaml -f k8s/devops/workflowtemplate-roadmap-implement.yaml`, `uv run devops prometheus query 'max by (row) (devops_cli_service_job_create_refused{job="roadmap-service",row=~"stage|implement"})'`, `uv run devops prometheus query 'sum(increase(devops_cli_roadmap_stage_total{result="staged"}[1d]))'` and `kubectl get pod -n devops -l app.kubernetes.io/component=roadmap-stage -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.phase}{" "}{range .status.containerStatuses[*]}{.name}={.ready}{" "}{end}{"sidecars:"}{range .status.initContainerStatuses[*]}{.name}={.ready}{" "}{end}{"\n"}{end}'`, and post the results in one comment on #10353. The dry run should exit 0 with both objects admitted, both rows should show 0, the staged count should be above 0 once a stage unit has run, and the agent step pod of that unit should show the phase `Running` while it works, with `gateway-proxy` started as a sidecar.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
