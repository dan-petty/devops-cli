# ai-gateway-loopback-proxy Specification

## Purpose

The model key of an agent pod lives in a loopback proxy of that pod and in no process of the agent container, so a model command of the agent reads no key while the agent still calls the AI gateway. This capability holds the proxy and the manifest and admission-policy limits of the two Argo WorkflowTemplates that run an agent.

## Requirements

### Requirement: The proxy sets the gateway key on each forwarded request

The `gateway-proxy` sidecar of an agent pod SHALL listen on `127.0.0.1` only, SHALL replace the `Authorization` header of the client request with `Authorization: Bearer <key>`, and SHALL send each event of a streamed reply without buffering.

#### Scenario: A stage unit calls the gateway through the proxy

- **WHEN** a stage unit runs after Application `devops` synced the change, and `uv run devops prometheus query 'sum(increase(devops_cli_roadmap_stage_total{result="staged"}[1d]))'` runs.
- **THEN** The query shows a value above 0, although the `agent` container holds no model key.

### Requirement: The proxy forwards to the gateway only and writes no key to a log

The proxy SHALL forward a request only to the configured LLM gateway, SHALL answer HTTP 400 to a request target that does not start with `/`, and MUST NOT write the key value to its log.

#### Scenario: A request that names another origin

- **WHEN** an agent runs `kubectl exec -n devops <agent pod> -c gateway-proxy -- sh -c 'printf "GET http://other.example/ HTTP/1.1\r\nHost: other.example\r\nConnection: close\r\n\r\n" | nc 127.0.0.1 4100'`.
- **THEN** The proxy answers HTTP 400.

### Requirement: The model key of the two Argo agent pods sits in the gateway-proxy sidecar

The `agent` container of WorkflowTemplates `roadmap-implement` and `roadmap-stage` SHALL hold no `DEVOPS_CLI_AI_API_KEY` and SHALL set `DEVOPS_CLI_AI_GATEWAY_URL` to `http://127.0.0.1:4100/v1`. Each of those two pods SHALL hold the init container `gateway-proxy` with `restartPolicy: Always`, which reads `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key`, key `api-key`, and mounts no volume that the agent container writes.

#### Scenario: The validators accept the two templates

- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files`, `uv run pre-commit run argo-lint --hook-stage manual --all-files` and `uv run devops k8s lint k8s/devops` run on the change.
- **THEN** Each command exits 0.

#### Scenario: The executor of the agent holds no key

- **WHEN** an agent runs `kubectl exec -n devops <agent pod> -c <agent container> -- sh -c 'tr "\0" "\n" < /proc/1/environ | grep -c "^DEVOPS_CLI_AI_API_KEY="'` on a pod of the merged templates.
- **THEN** The command prints `0`.

### Requirement: The admission policy limits the model key to the gateway-proxy sidecar

ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL admit the model key in WorkflowTemplates `roadmap-implement` and `roadmap-stage` only on the `gateway-proxy` init container, from Secret `devops-jobs-llm-key`, key `api-key`.

#### Scenario: The API server refuses a template with the key on the agent

- **WHEN** an agent runs `kubectl apply --dry-run=server` on a copy of `k8s/devops/workflowtemplate-stage.yaml` that sets the model key on the `agent` container.
- **THEN** The API server refuses the copy and names the policy.

### Requirement: The Service reads the unit log, not the proxy log

For a pod with a sidecar, which is an init container whose `restartPolicy` is `Always`, `log_tail` with no container name and `pod_end` SHALL leave out the sidecar. They SHALL read the containers of the unit only.

#### Scenario: The agent works beside the running proxy

- **WHEN** a unit pod has a running sidecar `gateway-proxy` and a running container `main` or `agent`, and `log_tail` reads the Workflow with no container name
- **THEN** it returns the log of `main` or `agent`

#### Scenario: The proxy ends with a failure status after the unit

- **WHEN** `main` ended with exit status 1 and the sidecar ended with exit status 137
- **THEN** `pod_end` gives exit status 1, and `log_tail` returns the log of `main`

#### Scenario: The unit never started

- **WHEN** only the sidecar of a unit pod has started
- **THEN** `log_tail` returns an empty text and `pod_end` gives no exit status

### Requirement: Pending an agent after the release

After the release (earliest start: the merge and the Argo CD sync of Application `devops`; latest start: 30 days after the merge), an agent MUST verify that the API server admits both updated WorkflowTemplates, that the rows `stage` and `implement` create their units, and that a stage unit reached the gateway through the proxy.

#### Scenario: Post-release agent live proof

- **WHEN** Application `devops` has synced the merged change.
- **THEN** An agent runs `kubectl apply --dry-run=server -f k8s/devops/workflowtemplate-stage.yaml -f k8s/devops/workflowtemplate-roadmap-implement.yaml`, which exits 0, and `uv run devops prometheus query 'max by (row) (devops_cli_service_job_create_refused{job="roadmap-service",row=~"stage|implement"})'`, which shows 0 for both rows.

### Requirement: The Service reads the unit log, not the log of Argo

For the pod of a Workflow, `log_tail` with no container name and `pod_end` SHALL leave out the containers that Argo adds: `init` and `wait`, and `supervisor` in the init-less pod layout.

#### Scenario: Each layout of Argo

- **WHEN** a unit pod has a running container `wait` or `supervisor` before a running container `main`, and `log_tail` reads the Workflow with no container name
- **THEN** it returns the log of `main`

#### Scenario: The container of Argo ends with a failure status

- **WHEN** `main` ended with exit status 75 and `wait` or `supervisor` ended with exit status 1
- **THEN** `pod_end` gives exit status 75
