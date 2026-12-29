# Design: #12054 give the plan of an alert the live values of its rule

Sample source: https://prometheus.io/docs/prometheus/latest/querying/api/

The shapes of `/api/v1/rules`, `/api/v1/query` and `/api/v1/query_range` are the schema of that page: `data.groups[].rules[]` with `name`, `type` and `query`; `data.result[].{metric, value}` with `value` as `[<unix time>, "<value>"]`; and `data.result[].{metric, values}` with `values` as `[[<unix time>, "<value>"], ...]`. `PrometheusQueryResult.from_instant_response` at `src/devops_cli/models/prometheus.py:75` and `from_range_response` at line 91 parse the last two. The first test of the change, the firing alert series, uses the rules reply and the instant reply of that shape.

## Context

`prepare` reads the alert facts in `_alert_of` at `src/devops_cli/roadmap/stage/stage_job_phases.py:359`: `alert_firing` at `src/devops_cli/roadmap/stage/stage_plan_checks.py:191` reads Alertmanager, then `alert_facts` at line 221 reads the filing time and the merged commits that name the alert. `AlertFacts` at line 170 holds `name`, `filed`, `changes` and `firing`, and `StageAgentInput.alert` at `src/devops_cli/roadmap/stage/stage_job_phases.py:259` writes it to `work/input.json`. `stage_task` at line 698 renders it into the task with the message `stage_agent_task_alert` at `src/devops_cli/lang/en/messages.py:4549`.

The Prometheus client of the project is `PrometheusClient` at `src/devops_cli/prometheus/client.py:140`: `query` at line 169, `query_range` at line 177, `rules` at line 198, `ServiceRequestError` on a failed request at line 217 through `service_error("Prometheus", ...)`, and `PrometheusContentTypeError` at line 59 for an answer that is not JSON. `PrometheusContentTypeError` is a `ValueError` and no `DevOpsCLIError`, so `src/devops_cli/roadmap/incident.py:783` wraps it in `ConfigurationError`; the plan does the same.

A failed read that raises a `DevOpsCLIError` leaves `_decide` unchecked, because `ITEM_ERRORS` at `src/devops_cli/roadmap/stage/stage.py:1109` holds neither `ServiceRequestError` nor `ConfigurationError`. `except DevOpsCLIError` at `src/devops_cli/roadmap/stage/stage_job_phases.py:655` then returns `stage_error_end(...)`, which records the class `ci_infra`, writes no `work/input.json` and exits 75; `tests/roadmap/stage/test_roadmap_stage_plan_checks.py:955` pins that path for the Alertmanager read.

The pod has no path to Prometheus on this tree. `kubectl kustomize k8s/devops` renders 40 NetworkPolicies, 2 of them select `app.kubernetes.io/component: roadmap-stage`, and neither admits TCP 9090; 6 admit TCP 9090 (`grade-check-loki-egress`, `mcp-server-egress`, `openrouter-reconcile-egress`, `project-review`, `roadmap-brain-prometheus-egress`, `roadmap-incident-egress`). `git grep -n "DEVOPS_CLI_PROMETHEUS_URL" -- k8s/devops/workflowtemplate-stage.yaml` prints nothing, and ConfigMap `devops-cli-config` sets no `prometheus.url`.

## Goals / Non-Goals

Goals:

- The stage input of an alert issue holds the rule expression and the text of each series of its expression, with the instant value and the 7-day maximum and minimum.
- A failed Prometheus read ends the item as `ci_infra` with no plan and no agent input.
- The Prometheus text is masked and bounded, and the agent phase holds no Prometheus URL, no credential and no Prometheus call.
- The task of the agent forbids a plan that returns the item for a live read of a series that the stage input holds.
- The stage pods read Prometheus on TCP 9090 only through the GET-only route of the proxy `agent-egress`, and a post-release agent probe proves the path. No NetworkPolicy gives the stage pod egress to namespace `monitoring` on TCP 9090.

Non-Goals:

- Changing the alert incident job, the refine steps or the silences logic.
- Changing the plan checks of `publish`: no text check for the no-return rule.
- Adding the ingress rule of namespace `monitoring`, which lives in `dan-petty/homelab`.
- Reading the series of an issue that reports no alert.

## Decisions

### Read Prometheus with the existing `PrometheusClient`

`prometheus-api-client` (https://deps.dev/pypi/prometheus-api-client) covers the three reads and gives no egress check, no retry, no masking and no `ci_infra` class. `PrometheusClient` at `src/devops_cli/prometheus/client.py:140` already holds the three calls and the egress check of the project, so the change adds no dependency and no config key.

### One read function, `alert_prometheus`, in `stage_plan_checks.py`

`alert_prometheus(prometheus_url: str | None, name: str, *, now: datetime) -> PrometheusFacts` in `src/devops_cli/roadmap/stage/stage_plan_checks.py` does the three reads and returns the data:

- `prometheus.url` unset raises `ConfigurationError` naming `prometheus.url`, before any request, as `alert_firing` at line 197 does for `roadmap.incident.alertmanager_url`.
- One `with PrometheusClient(prometheus_url, EgressLevel.PRIVATE, timeout=CONST_ROADMAP_STAGE_PROMETHEUS_TIMEOUT_SECONDS)` block holds the three requests, with the timeout `CONST_ROADMAP_STAGE_PROMETHEUS_TIMEOUT_SECONDS = 120.0` beside `CONST_ROADMAP_STAGE_ALERT_RANGE_STEP`. On 2026-12-29 the live 7-day range read at 5 minutes took 20 to 28 seconds for the expression of `KubePodNotReady`; 120 seconds is the default of `--query.timeout` in Prometheus, and the pod has a deadline of 3 hours. The constant of the incident step stays as it is.
- `PrometheusContentTypeError` becomes `ConfigurationError(f"prometheus.url: {exc}")`, as at `src/devops_cli/roadmap/incident.py:783`.
- A reply whose `status` is not `success` raises `ServiceRequestError` with `service="Prometheus"`, `status_code=None`, `attempts=1` and `seconds=0.0`, in the shape of `_reply_error` at `src/devops_cli/roadmap/incident.py:444`.

`PrometheusFacts` is a frozen model with `extra="forbid"`, as `AlertFacts` at line 170 is. It holds `rules: tuple[PrometheusRuleFacts, ...]` and `truncated: bool`, and `PrometheusRuleFacts` holds `expression: str` and `text: str`, the masked, bounded text of the series of that expression, one line for each series. An empty `rules` means that the rules reply held no alerting rule named `name`.

`AlertFacts` gains `prometheus: PrometheusFacts | None = None`, and `AlertFacts` is a model with `extra="forbid"`, so the stage input holds the Prometheus facts next to the alert facts.

`_alert_of` at `src/devops_cli/roadmap/stage/stage_job_phases.py:359` calls `alert_prometheus` after the quiet-close decision and before it returns the facts: a quiet alert that a merged `fix` commit closes plans nothing, so it reads no rule, and a failed Prometheus read never stops a close. The error leaves `_alert_of` and the run ends as `ci_infra` through `except DevOpsCLIError` at line 655.

### Find each alerting rule of the name and read its expression

The lookup walks `data.groups[].rules[]` of `client.rules()` and takes each rule whose `name` equals the alert name and whose `type` is `alerting`; a rule of the type `recording` of that name is no alert rule. Two alerting rules can hold one name with two expressions, so the read holds each of them with the series of its own expression, and the two limits apply to the total of each of them. A rules reply with no such rule gives no rule entry, sends no instant query and no range query, and the task states that Prometheus held no alerting rule of that name.

That is not a `ci_infra` failure on purpose: an alert that a change renamed or deleted, as #10066 replaced the alert of #10056, leaves no rule, and a plan of that issue must still be able to say `Premise verdict: false` and name the replacement. A `ci_infra` end would retry the item forever.

### The 7-day range and its bounds

The instant read is `client.query(expression)`, parsed with `PrometheusQueryResult.from_instant_response`. The range read runs only when `selectors(expression)` at `src/devops_cli/prometheus/promql.py:389` is not empty: that function returns `[]` for `1` and for `vector(1)` and one selector for `up == 0`, so an expression with no series gets no range and no maximum or minimum. The range read runs also when the instant reply holds no series: an expression such as `up == 0` returns a series only while its condition is true, and a stopped alert keeps its range values.

The range is `client.query_range(expression, start=..., end=..., step=CONST_ROADMAP_STAGE_ALERT_RANGE_STEP)` over `CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS = 7` days. The step is 5 minutes and not the one day of `daily_range` at `src/devops_cli/roadmap/job_grade_report.py:1277`: on 2026-12-29 the live Prometheus showed 259 of 275 warning alert series with a 5-minute step and 84 with a daily step. Seven days at 5 minutes gives about 2,017 samples for each series, below the limit of 11,000 of Prometheus. Both constants go in `src/devops_cli/config/constants.py` beside `CONST_ROADMAP_STAGE_ALERT_MAX_CHANGES`.

The maximum and the minimum of a series come from the `float` of each of its finite samples in the range reply, and the text holds the sample text of the largest and of the smallest sample as Prometheus gave it, so no number is reformatted. The range series is matched to the instant series by its whole label set, so a series that the range reply does not hold keeps its value and shows no maximum or minimum.

### Render, mask and bound the text

The text holds one line for each series of the instant reply first, and then one line for each series that only the range reply holds: the label set as `name="value"` pairs joined with `, `, then `value=<instant>` and `max=<max> min=<min>` where the range reply holds the series, or `value=none now` with its `max` and `min` for the other series of the range reply. The maximum and the minimum are the sample text of the largest and of the smallest finite sample, so no number is reformatted.

A series count above `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES` (20) drops the series past the limit and sets `truncated`, across all the rules together. The text then goes through `mask_secrets` at `src/devops_cli/security/sanitizer.py:1271`, and only then is it cut to `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS` (20000) characters with `truncated` set, because a cut before the masking could leave part of a secret in the text. Both constants go in `src/devops_cli/config/constants.py` beside `CONST_ROADMAP_STAGE_ALERT_MAX_CHANGES` at line 4539 and each gets an entry in the table of `tests/roadmap/test_roadmap_limit_classes.py`, as that constant does at line 966. The two limits bound what a plan request holds, so a reply of each series of a whole fleet cannot exhaust the model context.

### The task of the agent

`stage_task` at `src/devops_cli/roadmap/stage/stage_job_phases.py:698` appends one part after the alert part when `inputs.alert.prometheus` is not None, from new messages of `src/devops_cli/lang/en/messages.py`:

- `stage_agent_task_prometheus`: for each rule, the expression and the text as data. The message names the instant value, the `value=none now` line and the 7-day maximum and minimum, and states that a maximum and a minimum cover only the samples for which the condition of the expression was true.
- `stage_agent_task_prometheus_no_series`: the expression returned no series, only when both replies are empty.
- `stage_agent_task_prometheus_no_rule`: Prometheus held no alerting rule named `{alert}`.
- `stage_agent_task_prometheus_truncated`: the text is truncated at the two limits.
- `stage_agent_task_prometheus_rule` and `stage_agent_task_prometheus_rule_truncated`: the rule "The plan MUST NOT return this item for a live read of a series that this text holds", and, when the text is truncated, the same rule for the series that the text shows with the statement that a series that the limit removed can need a live read.

The rule stands in the task of one item and not in `src/devops_cli/ai/tasks/roadmap_stage_coder.md`, because the rule of line 36 of that prompt returns an item whose wanted result first needs a live read, and the exception holds only for the series that this one stage input carries. A plan reads the exception where it reads the data, and the prompt keeps its general rule. Its regression test `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` holds the prompt rules and stays as it is.

### Give the Prometheus URL to the `prepare` container only

`k8s/devops/workflowtemplate-stage.yaml` gains `DEVOPS_CLI_PROMETHEUS_URL`, the env of the `Variable()` marker of `prometheus.url` at `src/devops_cli/config/settings.py:562`, on the `prepare` container only, with the value `http://agent-egress.devops.svc.cluster.local:9090`: the GET-only read route of the proxy `agent-egress`. The `agent` and `main` containers stay without it, so the model key holder and the publisher hold no Prometheus address. The task holds no URL because no message of it names one.

### Read Prometheus through the route of the proxy `agent-egress`

The stage pod gets no egress rule for namespace `monitoring` on TCP 9090. A NetworkPolicy admits a port and not a path, and the Prometheus server of the cluster starts with `--web.enable-remote-write-receiver`, `--web.enable-otlp-receiver` and `--web.enable-lifecycle`: a pod that reaches TCP 9090 can write a series, reload the configuration or stop the server, with no credential. A NetworkPolicy selects a pod and not a container, so the `agent` container would have that path too. A longer text in `SECURITY.md` does not repair that.

The proxy `agent-egress` (`k8s/devops/agent-egress/`) already stands between the agent pods and their targets, and its configuration admits a request by method and path. `k8s/devops/agent-egress/config.yaml` gains one bind on port 9090 with an HTTP listener `prometheus-read`: the route `prometheus-read` matches only GET of the exact paths `/api/v1/rules`, `/api/v1/query` and `/api/v1/query_range`, with the backend `prometheus-server.monitoring.svc.cluster.local:9090`. On 2026-12-29 the pinned image `agentgateway:v1.8.1` with this route and a test server answered 200 to GET of the three paths and kept the query. These requests answered 404 and reached no server: `POST /api/v1/query`, `POST` and `PUT /-/quit`, `POST /-/reload`, `POST /api/v1/write`, `POST /api/v1/otlp/v1/metrics`, `GET /api/v1/rules/../../../-/quit`, and the same path with `%2f`.

The Deployment and the Service `agent-egress` gain port 9090 with the name `http-prometheus`. The policy `agent-egress-client` and `agent-egress-ingress` admit TCP 9090 beside TCP 3128, and `agent-egress-egress` admits TCP 9090 to namespace `monitoring`. The policy `roadmap-stage-prometheus-egress` is removed from `k8s/devops/networkpolicy.yaml`. The ingress policy of namespace `monitoring` in `dan-petty/homelab` admits the proxy pods on TCP 9090 and removes the rule for the stage pods (dan-petty/homelab#2528); this change must not merge before it. `DEVOPS_CLI_PROMETHEUS_URL` of `prepare` is `http://agent-egress.devops.svc.cluster.local:9090`. `SECURITY.md`, `docs/CLUSTER.md`, `docs/roadmap/stage.md` and the comments of the manifests record the route and the absence of a direct path.

### The tests

`tests/roadmap/stage/test_roadmap_stage_plan_checks.py` gains a `_prometheus` helper that sets `prometheus.url` and serves `/api/v1/rules`, `/api/v1/query` and `/api/v1/query_range` through `github_api.serve`, as `_alertmanager` at line 181 serves Alertmanager. `_alertmanager` calls it and passes the answers of a test through to it, so each existing alert test keeps its Prometheus read and passes. The new tests cover the firing series, both replies with no series, a series that only the range reply holds, the order of the instant and the range series, a series that the range reply does not hold, two rules with one name, the step and the window of the range request, the expression `1`, the rules reply with no rule, an HTTP error, a reply that is not JSON, a reply with the status `error`, the unset URL, a series limit over the bound, a character limit over the bound, a secret-looking label value, the agent phase with the prepare result, the truncated rule and the source of the module.

## Rejected alternatives

- **Add `prometheus-api-client`.** `https://deps.dev/pypi/prometheus-api-client` gives the three reads and no egress check, no retry, no masking and no `ci_infra` class; `src/devops_cli/prometheus/client.py:140` gives the three reads, and `CONTRIBUTING.md` rule "Open Tools and Dependencies" asks for one thin adapter and no second client of one service.
- **Call the Prometheus HTTP API directly from `stage_plan_checks.py`.** `PrometheusClient._get_json` at `src/devops_cli/prometheus/client.py:204` holds the `with` lifecycle check, the retry of `SERVICE_READ_RETRY`, the `service_error` mapping at line 217 and the `PrometheusContentTypeError` check; a second copy repeats all four.
- **Read Prometheus in the agent phase.** The issue requires that the agent phase gets no network access and no credential; the `agent` container reaches public hosts only through the proxy `agent-egress` at `k8s/devops/workflowtemplate-stage.yaml:34-37`, and this change gives it no direct cluster egress, no write path to Prometheus and no URL.
- **Pass the Prometheus URL to the agent.** Nothing of the task needs it, and the issue forbids it.
- **End as `ci_infra` when the rules reply holds no rule of the alert.** The plan of an alert that a change replaced, such as #10056, needs to write `Premise verdict: false` and name the replacement; a `ci_infra` end retries the item until the rule returns.
- **Attempt the range read for every expression.** `selectors("1")` at `src/devops_cli/prometheus/promql.py:389` is `[]`, so a constant expression returns one sample at each of the 7 steps with the same value; the read costs one request and bounds of one number, and the issue asks for the range where the expression permits one.
- **Use `validate_promql` to decide the range read.** `validate_promql` at `src/devops_cli/prometheus/promql.py:183` checks the syntax of brackets and durations; it says nothing about whether the expression gives a series.
- **Truncate the text before masking it.** A cut inside a secret leaves the first characters of the secret in the task; masking first and cutting after can cut a placeholder and no secret.
- **Hold the series as structured fields instead of one text.** The character limit applies to the text that the model reads; a structured series that exceeds it needs a cut at one record, and a text holds the limit at one place.
- **Add the no-return rule to `src/devops_cli/ai/tasks/roadmap_stage_coder.md`.** Line 36 of that prompt returns an item whose wanted result first needs a live read of a metric store, and the exception holds only for the series of one stage input; the prompt keeps its general rule and the task of the item holds the exception.
- **Add a `publish` check that refuses a plan which returns the item for a live read of a held series.** `false_premise` at `src/devops_cli/roadmap/stage/stage_plan_checks.py:299` reads an explicit verdict line, and no text check can tell a live read of a held series from a live read of another series.
- **Give the stage pod its own egress policy to namespace `monitoring` on TCP 9090.** A NetworkPolicy admits a port and not a path, so the `agent` container could call the write, reload and stop endpoints of Prometheus, with no credential. The route of the proxy admits only GET of the three read paths.
- **Put `prometheus.url` in ConfigMap `devops-cli-config`.** The ConfigMap is the configuration of each cluster Job, and the `agent` container reads it; the env on the `prepare` container gives the address to the one container that reads Prometheus.

## Risks / Trade-offs

- The route alone admits nothing: the ingress policy of namespace `monitoring` in `dan-petty/homelab` must admit the proxy pods on TCP 9090 and remove the rule for the stage pods (dan-petty/homelab#2528). This change must not merge before it. Until it lands, each alert issue that reaches the agent phase ends `ci_infra` and takes the retry of its class.
- A firing alert whose rule Prometheus holds no more reads `expression=None` and plans with the alert facts alone, as it does today.
- Each alert issue that reaches the agent phase costs at most 3 requests with the 120 s timeout `CONST_ROADMAP_STAGE_PROMETHEUS_TIMEOUT_SECONDS`; a Prometheus that does not answer delays the run by one timeout per request, and the retry class already waits after `ci_infra`.
- The `agent` container can call the GET-only route `prometheus-read` on TCP 9090, which admits only GET of the three read paths. It cannot call the write, reload or stop endpoints of Prometheus, because the route answers 404 to them. `SECURITY.md` records it.
- A series text at the character limit is cut in the middle of a line; the task states that the text is truncated, so the plan reads the earlier series as complete and the tail as partial.

## Migration Plan

1. Merge `dan-petty/homelab#2528`, which admits the proxy pods to Prometheus on TCP 9090 and removes the rule for the stage pods. This change must not merge before it.
2. Merge and release this change.
3. An agent runs the post-release probe of `/api/v1/rules` through `http://agent-egress.devops.svc.cluster.local:9090` earliest the day after the release and latest 14 days after it, and posts one comment with `status=200`.

Rollback: revert the commit. The stage stops reading Prometheus, the env and the proxy route go, and alert issues plan as they do today. No state or data change.

## Open Questions

- None.
