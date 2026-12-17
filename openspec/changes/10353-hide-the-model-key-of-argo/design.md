# Design

## Context

See `proposal.md` - Why. The `agent` container of `roadmap-implement` (`k8s/devops/workflowtemplate-roadmap-implement.yaml:221`) and of `roadmap-stage` (`k8s/devops/workflowtemplate-stage.yaml:245-247`) reads `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` (`k8s/devops/workflowtemplate-roadmap-implement.yaml:272-276`, `k8s/devops/workflowtemplate-stage.yaml:276-280`). Argo starts each of those containers with `argoexec emissary` as process 1, which holds the variables of the container (`docs/CLUSTER.md:106`). The agent phase clears the dumpable flag of its own process only (`src/devops_cli/core/process_hardening.py:19-21`).

The AI client reads the gateway base URL from `ai.gateway_url` (`k8s/devops/configmap.yaml:17`) and `DEVOPS_CLI_AI_GATEWAY_URL` overrides it (`docs/ENV_VARS.md:15`). The key comes from `DEVOPS_CLI_AI_API_KEY`. The gateway address is private, and `ai.allow_private_network` is `true` (`k8s/devops/configmap.yaml:18`).

## Goals / Non-Goals

**Goals:**

- No process of the `agent` container of `roadmap-implement` and `roadmap-stage` holds `DEVOPS_CLI_AI_API_KEY`, so `/proc/1/environ` of the pod holds no key.
- The agent still reaches the AI gateway and its model calls succeed.
- A model command cannot read the key, and cannot send it to another origin.
- The admission policy refuses the key on the `agent` container of those two templates.

**Non-Goals:**

- Change the other 7 `roadmap-*` WorkflowTemplates that read the key on a container (`roadmap-alternatives`, `roadmap-brain`, `roadmap-docs`, `roadmap-intake` with 2 templates, `roadmap-resolve`, `roadmap-split`, `roadmap-usage-errors`).
- Change the runner Job of CronJob `devops-cli-runner`, whose containers have `tini` as process 1.
- Move `agent` to an init container (#10284, closed as completed).
- Change ADR 0061 or the accepted risk that a model command can send the model key.

## Decisions

### D1: The key sits in a native sidecar init container of the agent pod

Each of the two templates gets one more container, `gateway-proxy`, as an init container of the template with `restartPolicy: Always` and the proxy command. The pod of a `container` or `containerSet` template already holds init containers of the template (`k8s/devops/workflowtemplate-stage.yaml:144-150`), and the pod reading of this repository already counts a started init container with `restartPolicy: Always` as a sidecar and toward READY (`src/devops_cli/models/k8s.py:142-163`, `src/devops_cli/models/k8s.py:349`). The sidecar mounts the `config` volume read-only at `/config` and sets `DEVOPS_CLI_CONFIG` and `DEVOPS_CLI_CONFIG_OVERRIDE` as the agent container does, so it reads `ai.gateway_url` from the same ConfigMap.

The sidecar sets `startupProbe` on TCP `127.0.0.1:4100`, `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` key `api-key`, and the resources `50m`/`64Mi` requests and `250m`/`128Mi` limits. `argo lint --offline` (Argo `v4.1.7`) and `kubeconform -strict` accept a `container` template and a `containerSet` template that hold such an init container (probe of the plan run).

The agent container loses the `DEVOPS_CLI_AI_API_KEY` entry and gets `DEVOPS_CLI_AI_GATEWAY_URL=http://127.0.0.1:4100/v1`. The port and the listen host are `CONST_AI_GATEWAY_PROXY_PORT` and `CONST_AI_GATEWAY_PROXY_HOST` in `src/devops_cli/config/constants.py`; no manifest or document writes the number twice.

### D2: The proxy serves on loopback and forwards through the HTTP entry point

`src/devops_cli/ai/gateway_proxy.py` serves with `http.server.ThreadingHTTPServer` bound to `(CONST_AI_GATEWAY_PROXY_HOST, port)` and refuses a listen host that is not loopback, as `devops mcp serve` refuses a remote host without `--allow-remote` (`SECURITY.md:66`). The forwarding client comes from `devops_cli.http.entry.async_http_client` at the level of `configured_level()` (`src/devops_cli/http/egress.py:67`), because the gateway address is private and `net-raw-http-client` refuses `http.client.HTTPSConnection` and `httpx2.<method>` under `src/` (`.ast-grep/rules/net-raw-http-client.yml`).

A request is forwarded to `<origin of ai.gateway_url><path of the request>`. The proxy refuses with HTTP 400 a request whose target is an absolute URI of another origin, drops the `Authorization` header of the client request, adds `Authorization: Bearer <key>` from `get_ai_api_key(settings)`, and streams the status, the headers and the body back. The proxy writes a line when it starts and a line for each refused request, which names the origin and no header value; it writes no line for a forwarded request, because the Service reads a changed pod log as progress of the unit (`docs/CLUSTER.md:96`).

The command `devops ai gateway proxy` in `src/devops_cli/commands/ai_gateway.py` starts it and exits 0 on SIGTERM, within the `terminationGracePeriodSeconds: 120` of the pods.

### D3: The AI client sends no Authorization header to a loopback gateway with no key

The chat client already omits the header when no key is set (`src/devops_cli/ai/client/openai.py:216`). The pydantic-ai path does not: `_resolve_remote_inferred_model` passes the placeholder `api-key-not-set` as the key (`src/devops_cli/ai/pydantic_ai_bridge.py:229`), and the OpenAI client of pydantic-ai sends it (probe of the plan run: `auth_headers: {'Authorization': 'Bearer api-key-not-set'}`).

`create_pydantic_ai_provider` builds the gateway client with the request hook `name_gateway_caller` (`src/devops_cli/ai/providers/__init__.py:183-191`). Add a second request hook that removes the `Authorization` header when the request host is a loopback address (`is_loopback_host`, `src/devops_cli/core/validation.py:250`) and the provider was given no key. The bridge passes that fact as a keyword argument, so a loopback gateway with a configured key keeps its header, and a gateway that is not loopback keeps the behavior it has.

### D4: The admission policy limits the key of the two templates to the sidecar

Add one validation to `roadmap-service-jobs` (`k8s/devops/roadmap-service/admissionpolicy.yaml`) after the existing WorkflowTemplate agent rule: for a WorkflowTemplate named `roadmap-implement` or `roadmap-stage`, every container of every template (`container`, `initContainers` and `containerSet.containers`) that reads `DEVOPS_CLI_AI_API_KEY` MUST be the container named `gateway-proxy`, and MUST read it from Secret `devops-jobs-llm-key`, key `api-key`. The rule is placed after the existing rule because `tests/k8s/test_devops_jobs_llm_key.py:118-122` picks the first validation that holds `object.kind != "WorkflowTemplate"`. The probe of the plan run with `celpy` shows that the rule admits both updated templates and `roadmap-alternatives`, and refuses a copy that moves the key back to `agent` and a copy whose sidecar reads the key from Secret `devops-cli`.

### D5: The post-release check runs a server-side dry run of the two templates

The Service job probe creates `Workflow` and `Job` objects (`src/devops_cli/roadmap/job_probe.py:11-16`, `src/devops_cli/k8s/cluster_job.py:392-412,446-462`), and the WorkflowTemplate rules of `roadmap-service-jobs` match only `workflowtemplates` (`k8s/devops/roadmap-service/admissionpolicy.yaml:51-55`). So the gauge `devops_cli_service_job_create_refused` of the rows `stage` and `implement` shows that the rows create their units; it shows no WorkflowTemplate admission. The post-release check runs `kubectl apply --dry-run=server` of both manifests, which the API server evaluates with the policy, and keeps the gauge query of the issue for the rows.

## Security

The agent container of both templates holds no key, so no process of it holds the key, and `/proc/1/environ` of the Argo executor of `agent` holds no key. A model command can still call `http://127.0.0.1:4100` and use the key against the gateway: that is the accepted risk of ADR 0061. It cannot read the key, and the proxy forwards to the configured gateway origin only. The sidecar holds the key in a container of the same pod that runs no command of the branch.

## Rejected alternatives

- **Per-unit virtual keys with a budget and an expiry (LiteLLM).** The key stays in `/proc/1/environ` of the Argo executor of the agent container (`docs/CLUSTER.md:106`), so a model command reads it; a budget and an expiry limit the damage only. The alternatives block of the issue of 2026-12-16 records the verdict `partly` for LiteLLM (`https://deps.dev/pypi/litellm`) for that reason.
- **An upstream Argo option that keeps the variable out of the executor or makes the executor non-dumpable.** The searches of the alternatives check of 2026-12-16 (10 searches, including `site:github.com/argoproj/argo-workflows "environ" executor secret` and `Argo Workflows containerSet executor process environment variables securityContext non-dumpable`) found no such option.
- **A `containerSet` container for the proxy.** Argo reads only the exit code of the container named `main` (`docs/CLUSTER.md:106`), and the containers of the `containerSet` are containers of the pod. A proxy that runs for the life of the pod would be a container of the set that never exits, and the pod of the template completes only when its containers end.
- **Move `agent` to an init container and keep the key there.** The pod is `Pending` while an init container works, and `KubePodNotReady` fired for a plan longer than 15 minutes (#10284, closed as completed; `docs/CLUSTER.md:106`).
- **A Secret volume file in the agent container.** The model command runs as uid 10001 of the same container and reads the mounted file, so the key stays readable to the command (`k8s/devops/workflowtemplate-roadmap-implement.yaml:302-305` mounts `config` read-only in the same container).
- **The Service job probe gauge alone as the post-release check.** The probe creates `Workflow` and `Job` objects (`src/devops_cli/roadmap/job_probe.py:11-16`), and the WorkflowTemplate rules of the policy match only `workflowtemplates` (`k8s/devops/roadmap-service/admissionpolicy.yaml:51-55`), so the gauge shows no refusal of a WorkflowTemplate.

## Risks / Trade-offs

- The agent pod gains a container: the pod requests and limits in `docs/CLUSTER.md:106` change, and the pod shows READY `2/2` for `roadmap-implement` and `3/3` for `roadmap-stage`, because the pod reading counts a sidecar init container in the READY total (`src/devops_cli/models/k8s.py:349`). The comment of the stage template records that a pod that is not ready fires `KubePodNotReady` after 15 minutes (`k8s/devops/workflowtemplate-stage.yaml:138-143`), so a sidecar that stays not ready fires that alert during a long plan.
- The other 7 `roadmap-*` WorkflowTemplates keep the key on their container. They are outside the two templates that the issue names, and the exposure stays.
- The runner Job of CronJob `devops-cli-runner` keeps the key on the `agent` container, whose process 1 is `tini`.
- A request that the proxy forwards adds one hop on loopback. The client keeps its retry and timeout settings.

## Open Questions

- Do the cluster and the Argo controller (Argo `v4.1.7`) accept an init container with `restartPolicy: Always` in the pod of a WorkflowTemplate, start the app containers once that container reports Started, hold them until its `startupProbe` succeeds, and end the sidecar when the app containers end? No command of this checkout proves it: the manifests pass `argo lint --offline` and `kubeconform -strict`, and the pod reading of this repository counts such an init container as a sidecar (`src/devops_cli/models/k8s.py:142-163`), but the cluster version and the controller are outside the checkout. Proof after the merge: read the status of the agent step pod of a stage or implement unit that ran after the sync with `kubectl get pod -n devops -l app.kubernetes.io/component=roadmap-stage -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.phase}{" "}{range .status.containerStatuses[*]}{.name}={.ready}{" "}{end}{"sidecars:"}{range .status.initContainerStatuses[*]}{.name}={.ready}{" "}{end}{"\n"}{end}'`, and the container `gateway-proxy` of that pod.
