# ai-gateway-routing Specification

## Purpose
What devops-cli does with the LLM gateway: the route status and the failover of `devops ai gateway`, the render of the Ollama tiers and of the gateway routes into the environment tree, and what a call of the CLI to the gateway sends and how long it waits. The gateway config itself is in the environment tree of the cluster.

## Requirements

### Requirement: A failover to direct Ollama keeps the model of the default route
When a virtual model fails over to `direct-ollama`, the route that the failover records SHALL name the target model of the virtual model's default route, on the default Ollama Service, with the backend type `failover:ollama`.

#### Scenario: devops-chat fails over
- **WHEN** `devops-chat` fails over on a new route table
- **THEN** its route names `qwen3.8:27b` on the default Ollama Service, with the backend type `failover:ollama`

### Requirement: The gateway status reports the routes in failover
`devops ai gateway status` SHALL name each virtual model whose route is a `failover:*` route, in the field `failover_routes` of its JSON and in a `Failover routes:` line of its table, and SHALL report the circuit breaker as tripped while such a route exists, also after a healthy probe of the gateway. A probe of the gateway SHALL NOT change a `failover:*` route.

#### Scenario: A healthy probe after a failover
- **WHEN** `devops-chat` fails over on a new route table, and then a probe of the gateway is healthy
- **THEN** the status is healthy, its circuit breaker is tripped, its `failover_routes` is `["devops-chat"]`, and the route table keeps the route of `devops-chat` to `qwen3.8:27b` with the backend type `failover:ollama`

#### Scenario: The table names the routes in failover and the reset
- **WHEN** `devops-chat` fails over, and then `devops ai gateway status` runs against a healthy gateway
- **THEN** its table contains `Failover routes: devops-chat` and names `--reset`, and the command exits 0

### Requirement: A failover reset restores the default routes
`devops ai gateway failover --reset` and the MCP tool `ai_gateway_failover` with `reset` SHALL write the default route of every virtual model to the route table, clear the circuit breaker, and name the virtual models that were in failover. A reset SHALL write the route table also when `--simulate` is given. The command SHALL refuse a reset with a virtual model, and a call with neither a virtual model nor `--reset`, as a usage error.

#### Scenario: A reset after a failover
- **WHEN** a route table holds a route that is not a default route, `devops-reasoning` fails over, and then a reset runs
- **THEN** the reset reports `restored_routes` `["devops-reasoning"]` and no tripped circuit breaker, and the route file holds no failover routes and no tripped circuit breaker

#### Scenario: The MCP tool resets
- **WHEN** `devops-chat` fails over, and then the MCP tool `ai_gateway_failover` runs with `reset` and its default `simulate`
- **THEN** the route file holds no failover routes and no tripped circuit breaker

#### Scenario: A reset with a virtual model
- **WHEN** `devops ai gateway failover devops-chat --reset` runs, or `devops ai gateway failover` runs with no virtual model and no `--reset`
- **THEN** the command exits 2

### Requirement: A saved route table keeps only failover state
The saved route table in `<data dir>/agent/gateway_state.json` SHALL keep only routes whose `backend_type` begins with `failover:`. When loading the route table, every non-failover route SHALL be taken from `DEFAULT_GATEWAY_ROUTES`. A non-failover route present in an existing saved route table SHALL NOT replace the default route.

#### Scenario: Route table loads with an old saved default route
- **WHEN** a saved route file holds an old non-failover route
- **THEN** the router initializes with the current default route for that virtual model

#### Scenario: Route table loads with a saved failover route
- **WHEN** a saved route file holds a route with a `failover:*` backend type
- **THEN** the router initializes with the saved failover route for that virtual model

### Requirement: The MCP gateway tools publish no URL
The MCP tools `ai_gateway_status`, `ai_gateway_model_info` and `ai_gateway_probe_backend` SHALL publish no gateway URL and no backend URL. `ai_gateway_status` and `ai_gateway_model_info` SHALL publish only `provider`. `ai_gateway_probe_backend` SHALL publish only `backend`. A call that gives a URL SHALL fail and send no request.

#### Scenario: The tool schemas
- **WHEN** an MCP client lists the tools
- **THEN** `ai_gateway_status` and `ai_gateway_model_info` publish the parameter `provider` and no other, and `ai_gateway_probe_backend` publishes the parameter `backend` and no other

#### Scenario: A call that gives a backend URL
- **WHEN** a client calls `ai_gateway_probe_backend` with `backend_url` set to a loopback URL
- **THEN** the call fails and the socket gets no dial to that host

#### Scenario: A call that gives a gateway URL
- **WHEN** a client calls `ai_gateway_model_info` or `ai_gateway_status` with `gateway_url` set to a public URL, and the AI API key is set
- **THEN** the call fails, the socket gets no dial to that host, and the AI API key is not on the wire

### Requirement: The MCP gateway tools dial the configured gateway at the configured level
Each of the three MCP gateway tools SHALL query the configured gateway or backend. It SHALL dial loopback and public addresses. It SHALL dial private addresses only when `ai.allow_private_network` is true.

#### Scenario: The configured service at the configured level
- **WHEN** a tool runs, and the host of `ai.gateway_url` or `ai.ollama_urls` answers `127.0.0.1` or `192.0.2.10`
- **THEN** the tool dials `127.0.0.1` whatever `ai.allow_private_network` says, and dials `192.0.2.10` only when `ai.allow_private_network` is true

#### Scenario: The key goes to the configured gateway
- **WHEN** `ai_gateway_model_info` runs with the AI API key set
- **THEN** the request to the host of `ai.gateway_url` carries the key

### Requirement: The AI API key goes only to the configured gateway
The model query of a gateway SHALL send the AI API key only to a configured gateway. A configured gateway has the scheme, host and port of `ai.gateway_url`. `devops ai gateway model info` and `devops ai gateway tune` SHALL get this rule. A URL of another origin SHALL get no key, and so SHALL any URL when no gateway is configured. When such a gateway answers HTTP 401 or 403 and a key is set, the error SHALL say that the gateway got no key. It SHALL NOT ask for a key.

#### Scenario: The configured origin
- **WHEN** `--gateway-url` has the origin of `ai.gateway_url`, with the same path, another path or another spelling of the host
- **THEN** the request carries the AI API key

#### Scenario: Another origin
- **WHEN** `--gateway-url` has another host, another port, a port that starts with the configured port, or another scheme, or no gateway is configured
- **THEN** the request carries no AI API key

#### Scenario: Another gateway refuses the request
- **WHEN** a gateway of another origin answers HTTP 401 and the AI API key is set
- **THEN** the error says that this gateway got no key, because the key goes only to the configured gateway
- **AND** the error holds the host and port of that gateway and no URL

### Requirement: An embedding-only tier serves embedding models first
A tier at or below `embedding_only` SHALL keep one model loaded, SHALL set `LLAMA_ARG_THREADS` to 1, SHALL have the speed tier `embed` and a name with `embed`, and each of its gateway deployments SHALL have the order of `embedding_order` (positive integer, default 1). The render SHALL fail and name each group when a generation deployment names such a tier.

#### Scenario: An embedding-only tier
- **WHEN** a tier is rendered at or below `embedding_only`
- **THEN** `OLLAMA_MAX_LOADED_MODELS` is 1, and `LLAMA_ARG_THREADS` is 1, and `OLLAMA_CONTEXT_LENGTH` is the largest RAG chunk, and each embedding deployment has order 1

#### Scenario: An embedding-only tier with custom embedding_order
- **WHEN** a tier is rendered at or below `embedding_only` with `embedding_order: 2`
- **THEN** each embedding deployment has order 2, and `embedding_order: 0` fails validation

#### Scenario: A chat tier keeps its CPU threads
- **WHEN** only `per_gpu` includes a tier
- **THEN** the tier does not set `LLAMA_ARG_THREADS`

#### Scenario: A chat route on an embedding-only tier
- **WHEN** a generation deployment names an embedding-only tier
- **THEN** the render fails, names the group and writes no file

### Requirement: A per-GPU tier runs one instance for each GPU
A tier at or below `per_gpu` SHALL render one DaemonSet, one Service and one gateway deployment for each GPU that its template names. Each DaemonSet SHALL claim one `nvidia.com/gpu`, SHALL set `OLLAMA_NOPRUNE`, and SHALL NOT set `OLLAMA_SCHED_SPREAD`. A later instance SHALL require a node with that many GPUs. The name and the VRAM labels of each SHALL give the VRAM of one GPU.

#### Scenario: Two GPUs at both thresholds
- **WHEN** the template of a 48 GiB tier with two GPUs is rendered at both thresholds
- **THEN** the output has `ollama-24gib-embed-gpu0` and `ollama-24gib-embed-gpu1`, and the Service of each selects only its instance

#### Scenario: The second instance
- **WHEN** the second instance is rendered
- **THEN** its node affinity requires an `nvidia.com/gpu.count` of 2 or more, and the first instance has no such requirement

#### Scenario: Each threshold acts alone
- **WHEN** only `per_gpu` includes a tier
- **THEN** each instance keeps the chat settings of the template, and none has an embedding deployment

### Requirement: A threshold with no tier to follow it is refused
The render SHALL fail for a threshold newer than the newest architecture of the tier templates.

#### Scenario: A newer threshold
- **WHEN** a threshold is `volta` and the newest architecture of the templates is `pascal`
- **THEN** the render fails and names `volta`

### Requirement: A request carries the output cap of its model or its task
The CLI SHALL set `max_tokens` on every request to a Claude group of the gateway, to `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS`, a value above the Anthropic default of 4096 output tokens, so that the reply of a stage plan is not cut. A request of a task that sets `ai.tasks.<task>.max_tokens` SHALL carry that value as `max_tokens`. A request of a task that sets none to a model that is not a Claude group SHALL set no `max_tokens`.

#### Scenario: A request to a Claude group
- **WHEN** an agent with a tool output sends a request to `claude-sonnet-5-5` through the gateway
- **THEN** the request body holds an output token limit above 4096

#### Scenario: A request to another model
- **WHEN** an agent sends a request to `devops-chat` or to `deepseek-v4.1-flash-1214` through the gateway
- **THEN** the request body holds the task limit of the task when it sets one, and no output token limit when the task sets none

#### Scenario: A task that sets its own output limit
- **WHEN** a task that sets `ai.tasks.stage.max_tokens` sends a request through the gateway
- **THEN** the request body holds that value as `max_tokens`

### Requirement: A request to a Claude group forbids parallel tool calls
The CLI SHALL set `parallel_tool_calls` to false on every request with tools to a Claude group of the gateway, so that the model makes one tool call per reply and the gateway joins no arguments of several calls into one JSON text. A request to a model that is not a Claude group SHALL set no `parallel_tool_calls`.

#### Scenario: A request to a Claude group
- **WHEN** an agent with a tool output sends a request to `claude-sonnet-5-5` through the gateway
- **THEN** the request body holds `parallel_tool_calls` with the value false

#### Scenario: A request to another model
- **WHEN** an agent sends a request to `devops-chat` or to `deepseek-v4.1-flash-1214` through the gateway
- **THEN** the request body holds no `parallel_tool_calls`

### Requirement: A gateway attempt ends before the deadline of the call
The default of `ai.request_timeout_seconds` SHALL be less than `CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS` and the `activeDeadlineSeconds` of `k8s/devops/runner-sizes/base/cronjob-runner.yaml`. The gateway config of the environment tree sets the router timeout, which has to be less than the call deadlines.

#### Scenario: The timeouts nest
- **WHEN** a person runs `kubectl -n llm get configmap -l app.kubernetes.io/name=llm-gateway -o yaml` and `kubectl -n devops get cronjob devops-cli-runner -o yaml` on the cluster
- **THEN** the router timeout and each deployment timeout of the gateway config are less than each default call deadline, and the default of `ai.request_timeout_seconds` is less than the stage margin and the `activeDeadlineSeconds` of the runner CronJob

### Requirement: A direct gateway call is sent again only after a failed connect
`LLMClient` with provider `gateway` SHALL send a call again only when its connect failed or it got no connection from the pool, at most `ai.max_retries` + 1 times. It SHALL not send a call again after a status of the gateway. A client of another provider SHALL keep the retries of its transport.

#### Scenario: The gateway answers 503
- **WHEN** `ai.max_retries` is 3 and the gateway answers a call with status 503
- **THEN** the gateway got 1 call, and the client raises `AIClientError` with status 503

#### Scenario: Each connect fails
- **WHEN** `ai.max_retries` is 3 and each connect to the gateway fails
- **THEN** the transport saw 4 calls, and the client raises `AIClientError`

### Requirement: A rendered tier keeps the annotations of its template that control no render
The render SHALL drop the annotations `llm.devops.io/gpu-count` and `llm.devops.io/embedding-model` of a tier template, which control the render, and SHALL keep each other annotation of the template on each tier that it writes, such as the reason of a kube-linter exception.

#### Scenario: A template with a kube-linter exception
- **WHEN** a tier template holds the two control annotations and the annotation `ignore-check.kube-linter.io/run-as-non-root`, and the render writes it at both thresholds or above both
- **THEN** each tier that the render writes holds only the annotation `ignore-check.kube-linter.io/run-as-non-root`

### Requirement: Live gateway status queries model info and marks static fallbacks not checked
When `GET /model/info` answers, `devops ai gateway status` SHALL authenticate with the configured AI API key (`get_ai_api_key`) and render each served group and deployment while preserving recorded failover routes in `gateway_state.json`. When `GET /model/info` does not answer, `devops ai gateway status` SHALL fall back to `DEFAULT_GATEWAY_ROUTES` and mark each fallback row as `not checked`.

#### Scenario: Live gateway answers model info with active failover
- **WHEN** `devops ai gateway status` runs with an AI API key configured, a recorded failover, and a gateway returning two `devops-chat` deployments and `qwen3-embedding:0.6b` from `GET /model/info`
- **THEN** `GET /model/info` carries the configured bearer key, both `devops-chat` deployments and `qwen3-embedding:0.6b` render (`checked: true`), and the failover record stays active

#### Scenario: Model info is unreachable
- **WHEN** `devops ai gateway status` runs and `GET /model/info` fails or times out
- **THEN** `DEFAULT_GATEWAY_ROUTES` render with `not checked` (`checked: false`)

### Requirement: The render follows the thresholds of the environment tree
`devops ai gateway render` SHALL read `embedding_only` and `per_gpu` from `llm/profiles/gpu-thresholds.yaml` of the environment tree, each a value of `nvidia.com/gpu.architecture`. A tier template SHALL be at or below a threshold when the newest architecture that it accepts is that architecture or an older one. A tier newer than both thresholds SHALL run as its template says, with no embedding deployment.

#### Scenario: A tier newer than both thresholds
- **WHEN** a tier that accepts `pascal` is rendered with the thresholds `maxwell` and `kepler`
- **THEN** its DaemonSet equals its template, and it has no embedding deployment

#### Scenario: An unknown architecture
- **WHEN** a threshold names an architecture that the label does not have
- **THEN** the load fails and names the value

### Requirement: GPU family label fallback for threshold selection
`_newest_architecture` SHALL read `nvidia.com/gpu.architecture` from DaemonSet `nodeSelectorTerms` first, and SHALL fall back to `nvidia.com/gpu.family` only when the template holds no `nvidia.com/gpu.architecture` expression.

#### Scenario: A tier uses the GPU family label as fallback
- **WHEN** a tier template holds `nvidia.com/gpu.family` with `ampere` and no `nvidia.com/gpu.architecture` expression
- **THEN** the threshold reader returns `ampere`

#### Scenario: A tier holds both architecture and family labels
- **WHEN** a tier template holds both `nvidia.com/gpu.architecture` and `nvidia.com/gpu.family` with different values
- **THEN** the threshold reader returns the `nvidia.com/gpu.architecture` value

### Requirement: A render writes only the rendered regions
`devops ai gateway render` SHALL write only the regions between the `rendered` lines of the profiles, the services and the gateway config of the tree. Without `--apply`, it SHALL show the diff and write no file. With `--check`, it SHALL print the unified diff and exit 1 when any region differs, SHALL exit 0 with no diff when current, SHALL write no file, and SHALL refuse `--check` together with `--apply` as a usage error.

#### Scenario: A second render
- **WHEN** the output of a render is rendered again with the same inputs
- **THEN** the output does not change

#### Scenario: A lower threshold
- **WHEN** an output of a higher threshold is rendered with a lower one
- **THEN** the output equals a render of the lower threshold from empty regions

#### Scenario: Check mode fails on a stale region and passes when current
- **WHEN** `devops ai gateway render --check --k8s-dir <dir>` runs on stale rendered regions vs current rendered regions
- **THEN** stale regions print a unified diff and exit 1 without writing files, current regions exit 0 with no diff without writing files, and `--check --apply` exits 2 as mutually exclusive

### Requirement: Embedding deployment id
The gateway render SHALL set `model_info.id` to the service name on each Ollama embedding deployment.

#### Scenario: Render names each embedding deployment
- **WHEN** `uv run pytest tests/ai/test_ai_gateway_render.py -k embedding_model_info_id` runs
- **THEN** The test passes and each rendered embedding deployment has a `model_info.id` equal to the service name of its `api_base` host.

### Requirement: Portkey gateway provider and settings key are removed
`AIConfig` SHALL NOT declare `portkey_url`, `CONST_REMOVED_CONFIG_KEYS` SHALL include `ai.portkey_url`, `CONST_AI_GATEWAY_PROVIDERS`, `CONST_AI_CASCADE_PROVIDERS`, and `CONST_AI_GATEWAY_URL_SETTINGS` SHALL hold no `portkey` entry, and `MANIFESTS_BY_STACK` SHALL hold no `llm/portkey/` path.

#### Scenario: Cascade builds with ai.portkey_url unset and removed key is refused
- **WHEN** `cascade` builds from settings without `ai.portkey_url`, and when a config file declaring `ai.portkey_url` is loaded
- **THEN** `cascade` resolves without `ConfigurationError` and includes only LiteLLM and Ollama, while loading `ai.portkey_url` fails naming `devops config unset ai.portkey_url`

### Requirement: Each accepted name of a Claude group gets the same request profile
The CLI SHALL give the Claude request profile and the Claude request settings to each accepted name of a Claude group of the gateway, whether the name is the alias, a provider-prefixed name or a gateway-prefixed name. The CLI MUST NOT give them to a gateway route that is not a Claude group, nor to a model of a direct provider.

#### Scenario: A provider-prefixed Claude name
- **WHEN** a model of `anthropic/claude-sonnet-5-5` is resolved with provider `gateway` and a gateway URL
- **THEN** the model has `supports_forced_tool_choice` false, `max_tokens` of 32000 and `parallel_tool_calls` false

#### Scenario: Alias and provider-prefixed name agree
- **WHEN** `claude-sonnet-5-5` and `anthropic/claude-sonnet-5-5` are resolved with provider `gateway` and a gateway URL
- **THEN** the two models have equal `supports_forced_tool_choice`, `max_tokens` and `parallel_tool_calls` values

#### Scenario: An OpenAI route on the gateway
- **WHEN** a model of `openai/gpt-4o` is resolved with provider `gateway` and a gateway URL
- **THEN** the model has `supports_forced_tool_choice` true and no `max_tokens` setting

#### Scenario: A direct Anthropic provider
- **WHEN** a model of `anthropic:claude-sonnet-5-5` is resolved with provider `anthropic`
- **THEN** the model takes no cache break and has no `max_tokens` or `parallel_tool_calls` setting, and its profile is the profile of the Anthropic provider

### Requirement: A request to a gateway chat model sends the reasoning effort of its task
The CLI SHALL send the setting `reasoning_effort` of the task on every request to a chat model of the gateway, from a structured call and from an agent run, and SHALL send no `reasoning_effort` field when neither the task nor `ai.reasoning_effort` names an effort. A task effort SHALL win over `ai.reasoning_effort`. The CLI MUST NOT set the effort on a model of a direct provider or on a decision model of the gateway.

#### Scenario: A task with an effort
- **WHEN** an agent sends a request to `claude-sonnet-5-5` of the gateway for a task whose `reasoning_effort` is `high`
- **THEN** the request body holds `reasoning_effort` with the value `high`

#### Scenario: A task with no effort
- **WHEN** an agent sends a request to `claude-sonnet-5-5` and no setting names an effort, and when a `chat_structured` call and a `build_agent` run of the task `refine` reach the gateway stub with no `reasoning_effort` under `ai.tasks.refine` and none under `ai`
- **THEN** each request body holds no `reasoning_effort` key

#### Scenario: A structured call of a task with an effort
- **WHEN** a `chat_structured` call runs for the task `refine` with `ai.tasks.refine.reasoning_effort` set to `low`, against a gateway stub that records the request body
- **THEN** the recorded request body holds `"reasoning_effort": "low"`

#### Scenario: An agent run of a task with an effort
- **WHEN** a `build_agent(task="refine")` run reaches the gateway stub with `ai.tasks.refine.reasoning_effort` set to `low`
- **THEN** the recorded request body holds `"reasoning_effort": "low"`

#### Scenario: The task effort wins over the global effort
- **WHEN** a request of the task `refine` reaches the gateway stub with `ai.reasoning_effort` set to `high` and `ai.tasks.refine.reasoning_effort` set to `low`
- **THEN** the recorded request body holds `"reasoning_effort": "low"`

#### Scenario: A model of a direct provider
- **WHEN** `anthropic:claude-sonnet-5-5` is resolved with provider `anthropic` and a task `reasoning_effort` of `high`
- **THEN** the model settings hold no `openai_reasoning_effort` key

#### Scenario: A decision model of the gateway
- **WHEN** `ai.tasks.refine.model` is `typesafe/jev-1.14` on provider `gateway` with `ai.tasks.refine.reasoning_effort` set to `high`, and a `build_agent(task="refine")` run and two `client.chat` calls of the task, one with no effort and one with `high`, reach the gateway stub
- **THEN** no recorded request body holds a `reasoning_effort` key, and only the first `client.chat` call reaches the stub
