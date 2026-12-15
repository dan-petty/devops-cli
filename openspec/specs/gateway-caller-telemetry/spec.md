# gateway-caller-telemetry Specification

## Purpose
How the callers of the LLM gateway are named and counted: the headers that devops-cli sends to name itself and its service, and the panels of the AI spend dashboard that read the gateway's own series.

## Requirements

### Requirement: A call to the gateway names devops-cli and its service
Each devops-cli chat call, embedding call and pydantic-ai model call to the gateway SHALL send `User-Agent: devops-cli/<release>` and `x-litellm-end-user-id` with the process's OTel service name. A call to another provider SHALL send no `x-litellm-end-user-id`.

#### Scenario: A chat call to the gateway
- **WHEN** an `LLMClient` with provider `gateway` sends a chat call, with `OTEL_SERVICE_NAME` unset or set to `roadmap-service`
- **THEN** the request's User-Agent is `devops-cli/<release>` and its `x-litellm-end-user-id` is `devops-cli` or `roadmap-service`

#### Scenario: An embedding call to the gateway
- **WHEN** an embeddings engine with provider `gateway` embeds one text
- **THEN** the request's User-Agent is `devops-cli/<release>` and its `x-litellm-end-user-id` is the process's service name

#### Scenario: A pydantic-ai agent call to the gateway
- **WHEN** a pydantic-ai agent runs on a model that `resolve_pydantic_ai_model` sends to the gateway
- **THEN** the request's User-Agent is `devops-cli/<release>`, not pydantic-ai's, and its `x-litellm-end-user-id` is the process's service name

#### Scenario: A chat call to another provider
- **WHEN** an `LLMClient` with provider `openai` sends a chat call
- **THEN** the request has no `x-litellm-end-user-id`

### Requirement: The broker names the installed release
The HTTP broker's default User-Agent SHALL be `devops-cli/<release>` of the installed release.

#### Scenario: The broker's request headers
- **WHEN** the broker builds the headers of a request that sets no User-Agent
- **THEN** the User-Agent is `devops-cli/<release>`

### Requirement: The request and token counts take gateway traffic from the gateway
AI Requests in Range SHALL count the gateway's chat and embedding requests with a 2xx status, and devops-cli's requests with `provider!="gateway"` and `cached="false"`. Tokens Processed in Range SHALL count the gateway's total tokens, and devops-cli's tokens with `provider!="gateway"`, `server!="cache"` and `type!="reasoning"`. Neither SHALL select devops-cli's `provider="gateway"` series.

#### Scenario: The two stat panels
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** each selects one gateway series and one devops-cli series with the matchers above, and neither names `provider="gateway"`

### Requirement: The dashboard shows the gateway's attempts, callers and coverage
The AI spend dashboard SHALL hold Gateway Attempts by Status (the gateway's chat and embedding requests by `status_code`), Gateway Requests by Caller (its replied requests by `end_user`), Gateway Tokens by Caller (its tokens by `end_user`), and devops-cli Coverage of Gateway Spend (devops-cli's `provider="gateway"` spend over the gateway's spend counter `litellm_spend_metric_total`, as a stat in percent that shows red under 0.95 and over 1.05).

#### Scenario: The gateway row
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** the attempts group by `status_code` and match no status, the two caller panels group by `end_user`, and the coverage stat divides `devops_cli_ai_spend_usd_total{provider="gateway"}` by `litellm_spend_metric_total`, in `percentunit`, with the threshold steps red, 0.95 text and 1.05 red

#### Scenario: The coverage of the fixture series
- **WHEN** promtool evaluates the coverage stat over 24 h of fixture series in which devops-cli counts $0.75 of each $1 that the gateway counts
- **THEN** the stat gives 0.75

### Requirement: The dashboard reads only gateway series that the gateway serves
Each gateway series that `ai-spend.json` reads SHALL be in the LiteLLM capture with each label that a query matches or groups by, and SHALL be read through `rate(` or `increase(`. A label that the query sets with `label_replace` SHALL need no gateway series that carries it, and a gateway label name in a string of the query SHALL NOT count as a read of a series.

#### Scenario: A raw read of a gateway counter
- **WHEN** a query reads `litellm_total_tokens_metric_total` outside `rate(` and `increase(`
- **THEN** the check names that read

#### Scenario: A label that the query sets
- **WHEN** a query groups by `backend`, which a `label_replace` of the query sets from `litellm_model_name`, and another query groups by `backend` with no `label_replace`
- **THEN** the check names only the second query

### Requirement: An empty service name still names devops-cli
`gateway_caller_headers` SHALL return a non-empty value for `x-litellm-end-user-id` on every gateway request, and the value SHALL be `devops-cli` when the process's OTel service name is empty.

#### Scenario: An empty OTel service name
- **WHEN** `OTEL_SERVICE_NAME` is set to an empty string
- **THEN** a chat call, an embedding call and a pydantic-ai agent call each send `x-litellm-end-user-id: devops-cli`

### Requirement: No query reads the dropped labels
Every query of `k8s/devops/dashboards/ai-spend.json` that reads a `litellm_` series MUST NOT group by or filter on `client_ip` or `user_agent`.

#### Scenario: The dashboards and the alerts ignore the labels
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` reads the target expressions of `ai-spend.json`
- **THEN** no `litellm_` expression names `client_ip` or `user_agent`

### Requirement: The spend panels take gateway spend from the gateway
Cloud Spend in Range, the spend target of each projection, Spend: USD per hour and Spend by provider and model: USD per hour SHALL read the gateway's spend counter `litellm_spend_metric_total` for a call through the gateway, and `devops_cli_ai_spend_usd_total{provider!="gateway"}` for a call that did not go through the gateway. No spend panel SHALL select devops-cli's `provider="gateway"` spend. Each stat SHALL fall back to 0 for each counter.

#### Scenario: Spend in range adds the gateway and the direct calls
- **WHEN** promtool evaluates Cloud Spend in Range over 24 h of fixture series: the gateway counter at $1 an hour, devops-cli's gateway spend at $0.75 an hour and its direct spend at $0.25 an hour
- **THEN** the panel gives $30, and devops-cli's gateway spend adds nothing

#### Scenario: The panel queries
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/ai-spend.json` runs
- **THEN** each spend target in the six spend panels reads both counters with `devops_cli_ai_spend_usd_total{provider!="gateway"}`, stats fall back to 0, and dashboard lint reports zero errors

### Requirement: A spend projection reads the last 7 days
The spend target of Projected 30-Day, 90-Day and 1-Year Run Rate SHALL read the spend rate of the last 7 days (`[7d]`), and SHALL NOT read `$__range`.

#### Scenario: The projection does not follow the range
- **WHEN** promtool evaluates the spend target of Projected 30-Day Run Rate with a range of 6 h and of 7 d
- **THEN** both give $900, the spend of 30 days at the rate of the last 7 days

### Requirement: The hourly spend panels draw bars that follow the step
Spend: USD per hour and Spend by provider and model: USD per hour SHALL draw bars of `increase(...[$__interval])` with a Min interval of `1h`, and SHALL follow the chart rules of the dashboards, so they SHALL NOT use `or vector(0)`.

#### Scenario: The hourly bars add up to the spend of the range
- **WHEN** promtool adds the 24 hourly bars of Spend: USD per hour and of Spend by provider and model: USD per hour over the fixture series
- **THEN** the bars of Spend: USD per hour add up to $30, and the bars by provider and model give $24 for the hosted model, $6 for the direct model and no bar for the local model that spent $0

#### Scenario: The panel settings
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/ai-spend.json` runs
- **THEN** each panel uses Min interval `1h`, draw style `bars`, and unit `currencyUSD`, and dashboard lint reports zero errors

### Requirement: The spend by provider panel names the provider first
The panel Spend by provider and model: USD per hour SHALL name the hosted provider first in its title and in each legend: `{{api_provider}}: {{model}}` for a call through the gateway and `{{provider}}: {{model}}` for a direct call.

#### Scenario: The legends
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/ai-spend.json` runs
- **THEN** the panel uses legends `{{api_provider}}: {{model}}` and `{{provider}}: {{model}}` with zero lint errors

### Requirement: Hourly request and token panels use gateway counters and follow the step
`Tokens per hour` and `Requests per hour` in `ai-spend.json` SHALL draw bars of `increase(...[$__interval])` with a Min interval of `1h`, reading gateway traffic from `litellm_total_tokens_metric_total` and `litellm_proxy_total_requests_metric_total` and direct calls with `provider!="gateway"`. Response Cache Hit Share, Gateway Attempts by Status, Gateway Requests by Caller and Gateway Tokens by Caller SHALL follow `$__interval`.

#### Scenario: Hourly request and token bars and 15m rolling queries evaluate cleanly
- **WHEN** promtool evaluates the `ai-spend.yaml` cases for hourly bars (`__interval: 1h`) and rolling panels (`__interval: 15m`)
- **THEN** the bars add up to the fixture total within 1% and the 15m queries return expected values

### Requirement: RAG spend panels include gateway spend
Spend: AI spend in the range, Spend: AI spend in the last day, and Spend: hourly AI spend by server in `k8s/devops/dashboards/devops-ai-rag.json` SHALL read `litellm_spend_metric_total` for gateway calls alongside `devops_cli_ai_spend_usd_total{provider!="gateway"}`.

#### Scenario: RAG spend queries include gateway spend
- **WHEN** promtool evaluates `devops-ai-rag.yaml` across sparse, zero-start, and counter-reset series
- **THEN** all spend cases pass and bars add up to the fixture totals within 1%

### Requirement: Run context for each agent run
The shared agent-run helper SHALL set a run id in a context variable for one run and SHALL reset it when the run ends.

#### Scenario: Run context set and reset
- **WHEN** a test enters the agent-run context for job `stage`, item `5437` and attempt `1`, then exits
- **THEN** the context holds a non-empty run id inside the block and holds `None` after exiting

### Requirement: Trace header from the run context
`gateway_caller_headers` SHALL include `CONST_AI_GATEWAY_TRACE_HEADER` (`x-litellm-trace-id`) with the active run id when the context holds one, and SHALL omit it otherwise.

#### Scenario: Header mapping with and without a run id
- **WHEN** a test sets the run context to `refine-5437-1-0123abcd` and calls `gateway_caller_headers()`
- **THEN** `x-litellm-trace-id` equals `refine-5437-1-0123abcd`, and outside any context the key is absent

### Requirement: Same run id for each request of a run
Each gateway request in one agent run through `LLMClient` or `build_agent` SHALL carry the same `x-litellm-trace-id`, calls in another run SHALL carry another value, and calls outside a run SHALL send no trace header.

#### Scenario: LLMClient and build_agent across two runs and outside
- **WHEN** tests make gateway requests with `LLMClient` and `build_agent` inside two runs and outside any run
- **THEN** requests inside each run share one `x-litellm-trace-id` that differs between runs, and requests outside carry none

### Requirement: Run id form
The run id SHALL match `^[a-z0-9][a-z0-9_-]*-[0-9]+-[0-9]+-[0-9a-f]{8}$`, SHALL have at most 64 characters, and SHALL hold no `@`.

#### Scenario: Run id from an email-like or long job name
- **WHEN** a test builds a run id for `refine@example.com`, item `5437`, and attempt `2`
- **THEN** the id matches `^[a-z0-9][a-z0-9_-]*-[0-9]+-[0-9]+-[0-9a-f]{8}$`, fits 64 characters, and holds no `@`

### Requirement: Gateway README names the run id header
`k8s/README.md` SHALL name `x-litellm-trace-id` and its `<job>-<item>-<attempt>-<8 hex>` run id form in a gateway section.

#### Scenario: Docs check passes with gateway README section
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` validates `k8s/README.md`
- **THEN** the docs check passes with the gateway section present

### Requirement: Gateway README names the spend metadata header
`k8s/README.md` SHALL document `x-litellm-spend-logs-metadata` (its JSON `{"repo": "<owner/name>"}` repository spend attribution form) in its gateway section.

#### Scenario: Docs check passes with gateway headers documented
- **WHEN** `uv run devops docs check` validates `k8s/README.md`
- **THEN** the docs check passes with the spend metadata header documented

### Requirement: Repository spend-log metadata from scope
Each gateway call inside an active `repo_scope` SHALL send the casefolded `RepoRef.key` (`owner/name`) as the `repo` entry of the `x-litellm-spend-logs-metadata` JSON header, and calls outside a scope MUST send no `repo` entry (clearing stale headers on reused requests).

#### Scenario: Scope sets and clears x-litellm-spend-logs-metadata
- **WHEN** a test enters `repo_scope("Dan-Petty/DevOps-CLI")`, checks `gateway_caller_headers()` and a gateway client call, then exits the scope and sends another call
- **THEN** calls inside the scope carry `x-litellm-spend-logs-metadata` decoding to `{"repo": "dan-petty/devops-cli"}`, and calls outside carry no `x-litellm-spend-logs-metadata` header

### Requirement: Job commands enter repository scope
`roadmap stage`, `roadmap implement`, `roadmap step fix-checks`, and `roadmap step fix-conflict` SHALL enter `repo_scope` for the resolved repository across their run so gateway requests carry `repo`.

#### Scenario: Job requests carry x-litellm-spend-logs-metadata
- **WHEN** tests run `roadmap implement`, `roadmap stage`, `roadmap step fix-checks`, and `roadmap step fix-conflict` with `--repo Dan-Petty/DevOps-CLI` around a gateway call
- **THEN** `gateway_caller_headers()` inside each run contains `x-litellm-spend-logs-metadata` with `{"repo": "dan-petty/devops-cli"}`
