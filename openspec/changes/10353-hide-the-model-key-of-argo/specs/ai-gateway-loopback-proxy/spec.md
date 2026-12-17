## Purpose

The model key of an agent pod lives in a loopback proxy of that pod and in no process of the agent container, so a model command of the agent reads no key while the agent still calls the AI gateway. This capability holds the proxy, the keyless call of the AI client to a loopback gateway, and the manifest and admission-policy limits of the two Argo WorkflowTemplates that run an agent.

## ADDED Requirements

### Requirement: The proxy adds the gateway key to each forwarded request

The gateway proxy of an agent pod SHALL listen on `127.0.0.1` only and SHALL refuse a listen host that is not a loopback address. It SHALL drop the `Authorization` header of the client request and SHALL add `Authorization: Bearer <key>` to each request that it forwards to the origin of `ai.gateway_url`.

#### Scenario: A request with no Authorization header

- **WHEN** `uv run pytest -n 4 tests/ai/test_gateway_proxy.py` sends a request with no `Authorization` header to a proxy whose gateway origin is a test upstream on loopback, and reads the request that the upstream receives.
- **THEN** The request that the upstream receives holds `Authorization: Bearer <key>`, and the address that the proxy bound is `127.0.0.1` on the configured port.

#### Scenario: A client header of another value

- **WHEN** `uv run pytest -n 4 tests/ai/test_gateway_proxy.py` sends a request whose `Authorization` header holds `Bearer client-value` to the proxy and reads the request that the upstream receives.
- **THEN** The request that the upstream receives holds `Authorization: Bearer <key>` and no value of the client request.

#### Scenario: A listen host that is not loopback

- **WHEN** `uv run pytest -n 4 tests/ai/test_gateway_proxy.py` starts the proxy with a listen host that is not a loopback address.
- **THEN** The proxy refuses to start, names the loopback rule in its error, and binds no address.

### Requirement: The proxy refuses another origin and writes no key to a log

The proxy SHALL forward a request only to the origin of `ai.gateway_url`, SHALL refuse a request whose target names another origin, and MUST NOT write the key value to a log record.

#### Scenario: A request that names another origin

- **WHEN** `uv run pytest -n 4 tests/ai/test_gateway_proxy.py` sends a request that names another origin to the proxy and captures the log records of the proxy.
- **THEN** The proxy answers HTTP 400, the test upstream receives no request, and the captured log records hold no key value.

#### Scenario: A forwarded request writes no key to a log

- **WHEN** `uv run pytest -n 4 tests/ai/test_gateway_proxy.py` sends a request that the proxy forwards and captures each log record of the proxy.
- **THEN** The captured log records hold no key value and no `Authorization` value of the client request.

### Requirement: The AI client sends no Authorization header to a loopback gateway with no key

When the gateway base URL is a loopback address and no model key is set, the AI client SHALL send no `Authorization` header, on the chat client path and on the pydantic-ai path of a roadmap step.

#### Scenario: A call with no model key

- **WHEN** `uv run pytest -n 4 tests/ai/client/test_ai_client_credentials.py` sends a chat call and resolves a pydantic-ai model with the gateway base URL at `http://127.0.0.1:4100/v1` and no `DEVOPS_CLI_AI_API_KEY`.
- **THEN** Each request that leaves the client holds no `Authorization` header.

#### Scenario: A call with a model key

- **WHEN** `uv run pytest -n 4 tests/ai/client/test_ai_client_credentials.py` sends a chat call and resolves a pydantic-ai model with the gateway base URL at `http://127.0.0.1:4100/v1` and a `DEVOPS_CLI_AI_API_KEY`.
- **THEN** Each request that leaves the client holds `Authorization: Bearer <key>`.

### Requirement: The model key of the two Argo agent pods sits in the gateway-proxy sidecar

The `agent` container of WorkflowTemplates `roadmap-implement` and `roadmap-stage` SHALL hold no `DEVOPS_CLI_AI_API_KEY` and SHALL set `DEVOPS_CLI_AI_GATEWAY_URL` to `http://127.0.0.1:4100/v1`. Each of those two pods SHALL hold the init container `gateway-proxy` with `restartPolicy: Always`, which runs the proxy command and reads `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key`, key `api-key`.

#### Scenario: kubeconform and argo-lint accept the two templates

- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files` run on the change.
- **THEN** Both commands exit 0 and validate `k8s/devops/workflowtemplate-roadmap-implement.yaml` and `k8s/devops/workflowtemplate-stage.yaml`.

#### Scenario: kube-linter accepts the manifests

- **WHEN** `uv run devops k8s lint k8s/devops` runs on the change.
- **THEN** The command exits 0.

### Requirement: The admission policy limits the model key to the gateway-proxy sidecar

ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL refuse `DEVOPS_CLI_AI_API_KEY` on the `agent` container of WorkflowTemplates `roadmap-implement` and `roadmap-stage`, and SHALL admit it in those two templates only on the `gateway-proxy` init container, from Secret `devops-jobs-llm-key`, key `api-key`.

#### Scenario: The policy on the two templates and on copies that break the rule

- **WHEN** `uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py::test_admission_policy_permits_the_model_key_only_on_the_gateway_proxy_sidecar` evaluates the rule on both templates, on a copy that moves the key back to `agent`, and on a copy whose sidecar reads the key from Secret `devops-cli`.
- **THEN** The policy admits both templates and refuses each copy.

#### Scenario: kubeconform validates the policy

- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs on the change.
- **THEN** The command exits 0 and validates `k8s/devops/roadmap-service/admissionpolicy.yaml`.

### Requirement: Pending an agent after the release

After the release (earliest start: the merge and the Argo CD sync of Application `devops`; latest start: 30 days after the merge), an agent MUST verify that the API server admits both updated WorkflowTemplates, that the rows `stage` and `implement` create their units, and that a stage unit reached the gateway through the proxy.

#### Scenario: Post-release agent live proof

- **WHEN** Application `devops` has synced the merged change.
- **THEN** An agent runs `kubectl apply --dry-run=server -f k8s/devops/workflowtemplate-stage.yaml -f k8s/devops/workflowtemplate-roadmap-implement.yaml`, which exits 0 with both objects admitted, runs `uv run devops prometheus query 'max by (row) (devops_cli_service_job_create_refused{job="roadmap-service",row=~"stage|implement"})'`, which shows 0 for the rows `stage` and `implement`, and runs `uv run devops prometheus query 'sum(increase(devops_cli_roadmap_stage_total{result="staged"}[1d]))'`, which shows a value above 0 when a stage unit ran after the sync.
