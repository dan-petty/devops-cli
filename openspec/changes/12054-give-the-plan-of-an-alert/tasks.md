# Tasks

## 1. Behavior: the Prometheus read of an alert issue

- [ ] 1.1 Write the failing tests of the Prometheus read in `tests/roadmap/stage/test_roadmap_stage_plan_checks.py`. Add a `_prometheus` helper that sets `prometheus.url` and serves `/api/v1/rules`, `/api/v1/query` and `/api/v1/query_range` through `github_api.serve`, and call it from `_alertmanager` so each existing alert test keeps its read. Cover the firing series of the rules and instant reply of the Prometheus HTTP API schema, the instant reply with no series, the rules reply with no rule of the alert, a rule of another name and a recording rule of that name, the 7-day range reply with its maximum and the minimum, the expression `1`, a series that the range reply does not hold, an HTTP error status on each of the three reads, a reply that is not JSON, a reply whose status is `error`, and an unset `prometheus.url`; also cover a reply over the series limit, a reply over the character limit, a reply inside the limits, a secret-looking label value, the task of the agent with the prepare result and the task with one held series. Each alert test asserts the exit 75 and the class `ci_infra` for a failed read, and no `work/input.json`, no branch and no pull request.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
- [ ] 1.2 Add the three constants to `src/devops_cli/config/constants.py` beside `CONST_ROADMAP_STAGE_ALERT_MAX_CHANGES`: `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES` = 20, `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS` = 20000 and `CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS` = 7, and add each of them to the table of `tests/roadmap/test_roadmap_limit_classes.py` with the class `kept` and the reason, as that constant has at line 966.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_limit_classes.py`
- [ ] 1.3 Read Prometheus in `prepare`: in `src/devops_cli/roadmap/stage/stage_plan_checks.py` add `PrometheusFacts`, the field `prometheus` of `AlertFacts`, and `alert_prometheus(prometheus_url, name, *, now)` with the rule lookup on `type == "alerting"` and `name`, the instant read, the range read with `daily_range(now, days=CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS)` when `selectors(expression)` is not empty, the rendering of the label sets with the value and the 7-day maximum and minimum, `mask_secrets` before the cut, the two bounds, the `truncated` flag, and the errors: `ConfigurationError` naming `prometheus.url` when the URL is unset and when the client raises `PrometheusContentTypeError`, and `ServiceRequestError` with `service="Prometheus"` when the reply status is not `success`. Call it from `_alert_of` in `src/devops_cli/roadmap/stage/stage_job_phases.py` after the quiet-close decision, and keep it out of `alert_facts`. Update the module docstring of `stage_plan_checks.py` and the docstring of `_alert_of`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
- [ ] 1.4 Put the Prometheus text in the task of the agent: add the messages `stage_agent_task_prometheus`, `stage_agent_task_prometheus_no_series`, `stage_agent_task_prometheus_no_rule` and the truncation sentence to `src/devops_cli/lang/en/messages.py`, and append the part in `stage_task` of `src/devops_cli/roadmap/stage/stage_job_phases.py` after the alert part, with the rule that the plan MUST NOT return the item for a live read of a series that the text holds.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
- [ ] 1.5 Regenerate the documents that the new messages and the setting description change.
  - Verification: `$ uv run devops docs generate`
- [ ] 1.6 Run the stage test suite and the static checks of the changed modules.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage`

## 2. Manifests: the Prometheus egress and the URL

- [ ] 2.1 Add NetworkPolicy `roadmap-stage-prometheus-egress` to `k8s/devops/networkpolicy.yaml` beside `roadmap-stage-alertmanager-egress`, with podSelector `app.kubernetes.io/component: roadmap-stage`, `policyTypes: [Egress]`, and one egress rule to namespace `monitoring` on TCP 9090, and a comment that names the read of `prepare` and the ingress change that the same read needs in `dan-petty/homelab`. Update the network comment of `k8s/devops/workflowtemplate-stage.yaml` to name the policy.
  - Verification: `$ uv run devops k8s lint k8s/devops`
- [ ] 2.2 Add the env `DEVOPS_CLI_PROMETHEUS_URL` to the `prepare` container of `k8s/devops/workflowtemplate-stage.yaml` only, and to neither the `agent` nor the `main` container, with the value that CronJob `roadmap-incident` sets at `k8s/devops/cronjob-roadmap-incident.yaml:110`.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 2.3 Render the product base and confirm the selector, the `policyTypes` and the TCP 9090 rule of `roadmap-stage-prometheus-egress`, and that the Alertmanager and valkey policies of the stage pod stay.
  - Verification: `$ kubectl kustomize k8s/devops`
- [ ] 2.4 Lint the product base.
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 3. Documents

- [ ] 3.1 Update `docs/roadmap/stage.md`: the alert paragraph of `prepare` names the rule, the instant value and the 7-day maximum and minimum that it reads from Prometheus at `prometheus.url`, the two bounds, the masking, and the no-return rule of the task; the paragraph on a failed read names a failed Prometheus read, an unset `prometheus.url` and a reply whose status is not `success`; and the Network paragraph names `roadmap-stage-prometheus-egress` and the ingress change in `dan-petty/homelab` that the read needs.
  - Verification: `$ uv run devops docs check`
- [ ] 3.2 Update `docs/CLUSTER.md`: the intro sentence on what a cluster Job reaches names Prometheus on TCP 9090 for the pods of WorkflowTemplate `roadmap-stage`, and the Network bullet of Stage Jobs names `roadmap-stage-prometheus-egress`, what `prepare` reads there, and the ingress change in `dan-petty/homelab`.
  - Verification: `$ uv run pre-commit run docs-check --hook-stage manual --all-files`
- [ ] 3.3 Update the row of the `agent` container of WorkflowTemplates `roadmap-implement` and `roadmap-stage` in `SECURITY.md` (line 175) to record that the stage pod also reaches the read-only Prometheus query API on TCP 9090 through `roadmap-stage-prometheus-egress`, next to the Alertmanager reach.
  - Verification: `$ uv run devops docs check`

## 4. Integration

- [ ] 4.1 Run the roadmap tests.
  - Verification: `$ uv run pytest -n 4 tests/roadmap`
- [ ] 4.2 Run the repository lint target.
  - Verification: `$ make lint`

## Workflow follow-up

- The pull request description names the ingress change that the same Prometheus read needs in `dan-petty/homelab`: the monitoring ingress policy admits the `app.kubernetes.io/component: roadmap-stage` pod label on TCP 9090, as it admits `app.kubernetes.io/name: roadmap-incident` today.
- Pending an agent: after the release and after the ingress policy of namespace `monitoring` in `dan-petty/homelab` admits the roadmap-stage pods to Prometheus on TCP 9090, with `prometheus.url` set to the cluster Prometheus base URL, run `uv run devops k8s probe --label app.kubernetes.io/name=devops-cli-job --label app.kubernetes.io/component=roadmap-stage --url "$(uv run devops config get prometheus.url)/api/v1/rules"` earliest the day after the release and latest 14 days after the release, and post one comment with its output; the result is `status=200`.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
