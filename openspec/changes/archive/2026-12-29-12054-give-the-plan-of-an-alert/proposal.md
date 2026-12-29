# Proposal: #12054 give the plan of an alert the live values of its rule

## Why

The stage plans an alert issue without the values that made the alert fire, so it returns items that one read of Prometheus makes buildable, and a person reads the value and edits the issue (#12054). For dan-petty/homelab#2515, one query of the label `problem` gave the cause and the complete fix.

The measurement in the issue covers 127 issues titled `warning alert <name>` that the incident row filed from 2026-12-18 to 2026-12-28 in all repositories: 6 closed by a merged Service pull request, 14 closed by the Service with no pull request, 102 closed by persons and their agents, 5 open, and 6 given the verdict `Premise verdict: false`, 3 of those for a missing live read.

## What Changes

- `prepare` reads the alerting rule named like the alert from Prometheus (`/api/v1/rules`) at `prometheus.url`, then the instant result of its expression, and, where the expression selects at least one series, the maximum and the minimum of each series over 7 days (`/api/v1/query_range`). It uses `PrometheusClient` of `src/devops_cli/prometheus/client.py` and adds no package.
- The stage input holds the expression and the series text, and the task of the agent holds the expression, each series label set with its instant value and its 7-day maximum and minimum. The text passes `mask_secrets`, keeps at most `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES` series and `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS` characters, and says when it is truncated.
- A rules reply that holds no alerting rule of the alert, an instant reply with no series, and a truncated reply each give one sentence in the task, so the plan reads them as facts.
- A failed Prometheus read, an unset `prometheus.url`, or a reply whose `status` is not `success` ends the item with the class `ci_infra` and writes no plan, as a failed Alertmanager read does.
- The agent phase receives no Prometheus URL and no credential: the `prepare` container of WorkflowTemplate `roadmap-stage` carries `DEVOPS_CLI_PROMETHEUS_URL` with the value `http://agent-egress.devops.svc.cluster.local:9090`, and the `agent` and `main` containers carry none.
- The task of the agent states that the plan MUST NOT return the item for a live read of a series that the stage input holds.
- `k8s/devops/agent-egress/config.yaml` adds the HTTP route `prometheus-read` on TCP 9090, which admits only GET of `/api/v1/rules`, `/api/v1/query` and `/api/v1/query_range`, and `k8s/devops/agent-egress/` exposes that port and admits it in its NetworkPolicies. The stage pod has no egress rule for namespace `monitoring` on TCP 9090, and `roadmap-stage-prometheus-egress` is removed. A NetworkPolicy admits a port and not a path, so the proxy route is the guard of the write, reload and stop endpoints of Prometheus.
- `docs/roadmap/stage.md`, `docs/CLUSTER.md` and `SECURITY.md` state the read, the path through the proxy and the reach of the `agent` container to the GET-only route.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/phases`: the stage input of an alert issue holds the Prometheus rule and the series of its expression, with a 7-day maximum and minimum; a failed Prometheus read ends the item as `ci_infra`; the text is masked and bounded; the agent phase receives no Prometheus URL; the task states the held series and forbids returning the item for a live read of one.
- `k8s-network-policies`: the proxy `agent-egress` reads Prometheus on TCP 9090 for the stage pod through the GET-only route `prometheus-read`, the stage pod has no egress rule for namespace `monitoring` on TCP 9090, the cluster document names the path, and a post-release agent probe proves the live path.

## Impact

- Code: `src/devops_cli/roadmap/stage/stage_plan_checks.py` (the rules, instant and range read, the rendering, the masking and the bounds), `src/devops_cli/roadmap/stage/stage_job_phases.py` (`_alert_of` and `stage_task`), `src/devops_cli/lang/en/messages.py`, `src/devops_cli/config/constants.py`. The change generates the stage input text and the task, which a consumer observes, so it carries a spec delta.
- Tests: `tests/roadmap/stage/test_roadmap_stage_plan_checks.py` and `tests/roadmap/test_roadmap_limit_classes.py`.
- Manifests: `k8s/devops/agent-egress/config.yaml`, `k8s/devops/agent-egress/deployment.yaml`, `k8s/devops/agent-egress/service.yaml`, `k8s/devops/agent-egress/networkpolicy.yaml`, `k8s/devops/networkpolicy.yaml` (removal of `roadmap-stage-prometheus-egress`), `k8s/devops/workflowtemplate-stage.yaml` (the `DEVOPS_CLI_PROMETHEUS_URL` env of the `prepare` container, its value and the network comment).
- Documents: `docs/roadmap/stage.md`, `docs/CLUSTER.md`, `SECURITY.md`, and the generated `docs/ENV_VARS.md` and `docs/CONFIGURATION.md`.
- The pull request depends on `dan-petty/homelab#2528`, which admits the proxy pods to Prometheus on TCP 9090 and removes the rule for the stage pods. That manifest is not in this repository, and this pull request must not merge before it.
- Per alert issue that reaches the agent, `prepare` makes 3 HTTP requests (one rules read, one instant query, one range query), each with the 120 s timeout `CONST_ROADMAP_STAGE_PROMETHEUS_TIMEOUT_SECONDS` and the retry of `SERVICE_READ_RETRY`. No new dependency, command or config key.
- Security: no container of a stage Job holds a Prometheus credential, because the Prometheus HTTP API that the stage reads takes none. The stage pod has no path to Prometheus itself. A NetworkPolicy admits a port and not a path, and Prometheus also takes a write, a reload and a stop on TCP 9090 with no credential, so the proxy route `prometheus-read` admits only GET of the three read paths. The `agent` container reaches that route on TCP 9090 too, and no Prometheus write, reload or stop; `SECURITY.md` records that reach next to the Alertmanager reach it records today.
- Rollback: revert the commit. The stage stops reading Prometheus and alert issues plan as they do today. No data or state change.
- It fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-28 considered `prometheus-api-client` (https://deps.dev/pypi/prometheus-api-client), MIT, last activity 2026-04-13. Its block says it reads the instant result, a range query and the alert rules, and that it gives no masking, no failure class and no NetworkPolicy.

The change adds no package. `PrometheusClient` at `src/devops_cli/prometheus/client.py:140` already reads `/api/v1/rules` (`rules`, line 198), `/api/v1/query` (`query`, line 169) and `/api/v1/query_range` (`query_range`, line 177) through the egress check and the retry of the project, and raises `ServiceRequestError` for a failed request (line 216). `PrometheusQueryResult.from_instant_response` and `from_range_response` at `src/devops_cli/models/prometheus.py:75` and `:91` parse the two replies. The change adds the rule lookup, the rendering, the masking, the bounds and the `ci_infra` mapping, and it deletes no internal code. To build the reads instead costs the egress check, the retry, the HTTP timeout and the error mapping that the client already holds: about 3,000 tokens of code to write, keep and fix, and about half a day of elapsed time.

## Feasibility

**Premise verdict:** holds

- **No stage or refine module reads Prometheus today.** `git grep -n "prometheus" -- src/devops_cli/roadmap/stage src/devops_cli/roadmap/refine` prints nothing, and `git grep -n "DEVOPS_CLI_PROMETHEUS_URL\|prometheus.url" -- src/devops_cli/roadmap/stage` prints nothing. The set is the 33 modules of `src/devops_cli/roadmap/stage/`, the 9 modules of `src/devops_cli/roadmap/refine/` and the 61 prompt files of `src/devops_cli/ai/tasks/`: 103 files, 0 of them with a Prometheus read or import. 2 of the 61 prompts, `benchmark_builtin_spec.md` and `benchmark_embedding_eval_pairs.md`, name Prometheus in benchmark data and read nothing. The only live alert read is `alert_firing` at `src/devops_cli/roadmap/stage/stage_plan_checks.py:191`, which reads Alertmanager.
- **The client the change reuses is there.** `kubectl version --client` prints `Client Version: v1.38.0`. `PrometheusClient` at `src/devops_cli/prometheus/client.py:140` holds `__enter__` at line 155 (which builds the HTTP client with `SERVICE_READ_RETRY`), `query` at line 169, `query_range` at line 177 and `rules` at line 198. A failed request raises `ServiceRequestError` at line 216 through `service_error("Prometheus", ...)`, and a reply that is not JSON raises `PrometheusContentTypeError`, which is a `ValueError` at line 59 and not a `DevOpsCLIError`: `src/devops_cli/roadmap/incident.py:783` wraps it in `ConfigurationError` for that reason, and this change does the same.
- **A failed read ends the item as `ci_infra` today.** `_decide` catches `ITEM_ERRORS` at `src/devops_cli/roadmap/stage/stage_job_phases.py:345` and `:352`, and `ITEM_ERRORS` at `src/devops_cli/roadmap/stage/stage.py:1109` holds no `ServiceRequestError` and no `ConfigurationError`, so both leave `_decide` and reach `except DevOpsCLIError` at `src/devops_cli/roadmap/stage/stage_job_phases.py:655`, which returns `stage_error_end(...)`. `tests/roadmap/stage/test_roadmap_stage_plan_checks.py:955` pins that path for the Alertmanager read: exit 75, class `ci_infra`, no `work/input.json`, no branch and no pull request.
- **The range and the parsing tools are there.** `daily_range(end, days)` at `src/devops_cli/roadmap/job_grade_report.py:1277` gives a `start`, an `end` and a `step` of `1d`. `selectors(expression)` at `src/devops_cli/prometheus/promql.py:389` gives `[]` for `1` and for `vector(1)`, and one selector for `up == 0`, so the expression that permits a range has a tool of the project. `PrometheusQueryResult.from_instant_response` and `from_range_response` at `src/devops_cli/models/prometheus.py:75` and `:91` parse the two reply shapes.
- **The network path is missing, and the count is measured.** `kubectl kustomize k8s/devops` (client v1.38.0, Kustomize v5.8.3) renders 40 NetworkPolicies; 2 of them select `app.kubernetes.io/component: roadmap-stage` (`roadmap-stage-alertmanager-egress`, `roadmap-stage-cache-egress`); 0 of those 2 admit TCP 9090; 6 of the 40 admit TCP 9090 (`grade-check-loki-egress`, `mcp-server-egress`, `openrouter-reconcile-egress`, `project-review`, `roadmap-brain-prometheus-egress`, `roadmap-incident-egress`). `git grep -n "DEVOPS_CLI_PROMETHEUS_URL" -- k8s/devops/workflowtemplate-stage.yaml` prints nothing, and ConfigMap `devops-cli-config` in `k8s/devops/configmap.yaml` sets no `prometheus.url`. The stage pod therefore reads nothing at Prometheus until this change adds the env and the proxy route.
- **The failing tests of the issue hold on this tree.** `tests/roadmap/stage/test_roadmap_stage_plan_checks.py` holds no test of a Prometheus read: `git grep -n "api/v1/rules\|api/v1/query" -- tests/roadmap/stage` prints nothing, so each of the 4 tests that the issue asks for fails on the base.
- The three alert issues that the issue names, dan-petty/homelab#2361, #2405 and #2515, are issues of another repository; their bodies are not in the snapshot of this repository and are not read here.
