# Tasks

## 1. Behavior: the Prometheus read of an alert issue

- [x] 1.1 Write the failing tests of the Prometheus read in `tests/roadmap/stage/test_roadmap_stage_plan_checks.py`. Add a `_prometheus` helper that sets `prometheus.url` and serves `/api/v1/rules`, `/api/v1/query` and `/api/v1/query_range` through `github_api.serve`, and call it from `_alertmanager` so each existing alert test keeps its read. Cover the firing series of the rules and instant reply of the Prometheus HTTP API schema, the instant reply with no series, the rules reply with no rule of the alert, a rule of another name and a recording rule of that name, the 7-day range reply with its maximum and the minimum, the expression `1`, a series that the range reply does not hold, an HTTP error status on each of the three reads, a reply that is not JSON, a reply whose status is `error`, and an unset `prometheus.url`; also cover a reply over the series limit, a reply over the character limit, a reply inside the limits, a secret-looking label value, the task of the agent with the prepare result and the task with one held series. Each alert test asserts the exit 75 and the class `ci_infra` for a failed read, and no `work/input.json`, no branch and no pull request.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
- [x] 1.2 Add the five constants to `src/devops_cli/config/constants.py` beside `CONST_ROADMAP_STAGE_ALERT_MAX_CHANGES`: `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES` = 20, `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS` = 20000, `CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS` = 7, `CONST_ROADMAP_STAGE_ALERT_RANGE_STEP` = `"5m"` and `CONST_ROADMAP_STAGE_PROMETHEUS_TIMEOUT_SECONDS` = 120.0, and add each of them to the table of `tests/roadmap/test_roadmap_limit_classes.py` with the class `kept` and the reason, as that constant has at line 966.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_limit_classes.py`
- [x] 1.3 Read Prometheus in `prepare`: in `src/devops_cli/roadmap/stage/stage_plan_checks.py` add `PrometheusFacts`, the field `prometheus` of `AlertFacts`, and `alert_prometheus(prometheus_url, name, *, now)` with the rule lookup on each alerting rule whose `name` matches, the instant read, the range read at step `CONST_ROADMAP_STAGE_ALERT_RANGE_STEP` over `CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS` days when `selectors(expression)` is not empty, the rendering of each series of the instant reply and then each other series of the range reply with the 7-day maximum and minimum, `mask_secrets` before the cut, the two bounds, the `truncated` flag, the timeout `CONST_ROADMAP_STAGE_PROMETHEUS_TIMEOUT_SECONDS`, and the errors: `ConfigurationError` naming `prometheus.url` when the URL is unset and when the client raises `PrometheusContentTypeError`, and `ServiceRequestError` with `service="Prometheus"` when the reply status is not `success`. Call it from `_alert_of` in `src/devops_cli/roadmap/stage/stage_job_phases.py` after the quiet-close decision, and keep it out of `alert_facts`. Update the module docstring of `stage_plan_checks.py` and the docstring of `_alert_of`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
- [x] 1.4 Put the Prometheus text in the task of the agent: add the messages `stage_agent_task_prometheus`, `stage_agent_task_prometheus_no_series`, `stage_agent_task_prometheus_no_rule` and the truncation sentence to `src/devops_cli/lang/en/messages.py`, and append the part in `stage_task` of `src/devops_cli/roadmap/stage/stage_job_phases.py` after the alert part, with the rule that the plan MUST NOT return the item for a live read of a series that the text holds.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
- [x] 1.5 Regenerate the documents that the new messages and the setting description change.
  - Verification: `$ uv run devops docs generate`
- [x] 1.6 Run the stage test suite and the static checks of the changed modules.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage`

## 2. Manifests: the proxy route and the URL

- [x] 2.1 Add the bind on port 9090 to `k8s/devops/agent-egress/config.yaml`, with the HTTP listener `prometheus-read`, a route of the same name that matches only GET of the exact paths `/api/v1/rules`, `/api/v1/query` and `/api/v1/query_range`, and the backend `prometheus-server.monitoring.svc.cluster.local:9090`. Give the comment the reason: Prometheus also takes a write, a reload and a stop on its port, and a NetworkPolicy admits a port and not a path.
  - Verification: `$ uv run devops k8s lint k8s/devops`
- [x] 2.2 Add port 9090 with the name `http-prometheus` to `k8s/devops/agent-egress/deployment.yaml` and `k8s/devops/agent-egress/service.yaml`. In `k8s/devops/agent-egress/networkpolicy.yaml`, admit TCP 9090 beside TCP 3128 in `agent-egress-client` and `agent-egress-ingress`, and admit TCP 9090 to namespace `monitoring` in `agent-egress-egress`. Remove NetworkPolicy `roadmap-stage-prometheus-egress` from `k8s/devops/networkpolicy.yaml`, so the stage pod has no egress rule for namespace `monitoring` on TCP 9090.
  - Verification: `$ uv run devops k8s lint k8s/devops`
- [x] 2.3 Add the env `DEVOPS_CLI_PROMETHEUS_URL` to the `prepare` container of `k8s/devops/workflowtemplate-stage.yaml` only, and to neither the `agent` nor the `main` container, with the value `http://agent-egress.devops.svc.cluster.local:9090`. Update the network comment of the template to name the route and the absence of a direct path.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [x] 2.4 Render the product base and confirm the route, the port name, the proxy NetworkPolicies, the absence of an egress rule for the stage pod to namespace `monitoring` on TCP 9090, and that the Alertmanager and valkey policies of the stage pod stay. Lint the product base.
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 3. Documents

- [x] 3.1 Update `docs/roadmap/stage.md`: the alert paragraph of `prepare` names the rule, the instant value and the 7-day maximum and minimum that it reads from Prometheus at `prometheus.url`, the two bounds, the masking, and the no-return rule of the task; the paragraph on a failed read names a failed Prometheus read, an unset `prometheus.url` and a reply whose status is not `success`; and the Network paragraph names the proxy route `prometheus-read` on TCP 9090, the GET-only three paths, the absence of a direct egress rule for namespace `monitoring`, and `dan-petty/homelab#2528`.
  - Verification: `$ uv run devops docs check`
- [x] 3.2 Update `docs/CLUSTER.md`: the intro sentence on what a cluster Job reaches names Prometheus on TCP 9090 for the pods of WorkflowTemplate `roadmap-stage` through the proxy `agent-egress`, and the Network bullet of Stage Jobs names the route, what `prepare` reads there, the absence of a direct egress rule, and `dan-petty/homelab#2528`.
  - Verification: `$ uv run pre-commit run docs-check --hook-stage manual --all-files`
- [x] 3.3 Update the row of the `agent` container of WorkflowTemplates `roadmap-implement` and `roadmap-stage` in `SECURITY.md` (line 175) to record that the stage pod reaches Prometheus on TCP 9090 only through the GET-only route `prometheus-read` of the proxy `agent-egress`, that the pod has no direct path, and that the write, reload and stop endpoints of Prometheus stay out of reach of the `agent` container, next to the Alertmanager reach.
  - Verification: `$ uv run devops docs check`

## 4. Integration

- [x] 4.1 Run the roadmap tests.
  - Verification: `$ uv run pytest -n 4 tests/roadmap`
- [x] 4.2 Run the repository lint target.
  - Verification: `$ make lint`

## Workflow follow-up

- The pull request depends on `dan-petty/homelab#2528`, which admits the proxy pods to Prometheus on TCP 9090 and removes the rule for the pods of `roadmap-stage`. This pull request must not merge before it.
- Pending an agent: after the release and after `dan-petty/homelab#2528` admits the proxy pods to Prometheus on TCP 9090 and removes the rule for the pods of `roadmap-stage`, run `uv run devops k8s probe --label app.kubernetes.io/name=devops-cli-job --label app.kubernetes.io/component=roadmap-stage --url "http://agent-egress.devops.svc.cluster.local:9090/api/v1/rules"` earliest the day after the release and latest 14 days after the release, and post one comment with its output; the result is `status=200`.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
