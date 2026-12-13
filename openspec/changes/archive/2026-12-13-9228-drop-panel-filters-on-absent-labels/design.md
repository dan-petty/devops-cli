# Design

## Context

See `proposal.md` for the defect and its evidence. The change touches four places:

- The two product dashboards hold the four affected panels. `rg -n 'webhook_deliveries_total.*repo=~' k8s/devops/dashboards` finds 4 expressions that hold 10 selectors in 2 panels, and `rg -n -F 'devops_cli_upstream_service_status{job=\"$job\",repo=\"$repo\"' k8s/devops/dashboards` finds 2 selectors in 2 panels.
- `SeriesSelector` (`src/devops_cli/prometheus/promql.py:196`) holds the metric and every label name of one selector, but not the matcher operators. `positive_matched_labels` (`:452`) is expression-wide and includes the labels of `!=` and `!~` matchers.
- `PrometheusClient` (`src/devops_cli/prometheus/client.py:121`) sends its reads through `_get_json` (`:171`), which applies the egress check, the retry policy and the JSON error handling.
- `lint_dashboard` (`src/devops_cli/grafana/linter.py:750`) and `lint_dashboard_files` (`:826`) hold the dashboard discovery and the finding format. `dashboards_lint` (`src/devops_cli/commands/grafana.py:404`) is the command that calls them.

The project already runs pint offline over the alert rules file (`.pre-commit-config.yaml:329-336`). pint reads Prometheus rule files, not dashboard JSON, so it cannot check a panel.

## Goals / Non-Goals

**Goals:**

- The four affected panels select only the labels that their metric carries.
- The fixture proves that the upstream status panels evaluate with the labels that the emitter writes.
- `devops grafana dashboards lint --live` finds a matcher on a label that a `devops_cli_` metric does not carry, with one request for each metric and no request without the option.
- The selector and the client expose the data that the live rule needs, without a second PromQL parser or a second HTTP client.

**Non-Goals:**

- No new capability, no new command and no new dependency.
- No live check of a metric that the project does not own. The rule reads only `devops_cli_` metrics, as `check_dashboard_series` does (`src/devops_cli/k8s/check.py:68-79`).
- No check of a matcher value. The rule compares label names only, as the issue asks.
- No change to the `repo` matcher of `devops_cli_service_jobs_total`, whose series carry that label.

## Decisions

1. **Remove only the `repo` matcher from the four panels.** Panels 22 and 23 lose `repo="$repo"`, and panels 46 and 61 lose `repo=~"$repo"` from each of their 10 `devops_cli_service_webhook_deliveries_total` selectors. The `repo` matcher stays on `devops_cli_service_jobs_total` in the same panels, because those series carry it (`tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml:92-102`). The first group of `project-metrics.yaml` loses `repo` from its input series, expressions, variables and expected samples. The two historical series with `indicator="major"` stay: they model the shape before #4701 and the issue's defect is the absent `repo` label, not the historical label. Their comment (`tests/fixtures/dashboard_queries/project-metrics.yaml:8-9`) stays correct.

2. **Add a group of webhook cases to `roadmap-service-telemetry.yaml`.** The group uses the `sparse_counter` shape, an interval of 15m and input series of `devops_cli_service_webhook_deliveries_total` with `job`, `provider`, `event` and `outcome`, and no `repo`. It gives one case for panel 61 target B and one for each of panel 46 targets A, B and C. The cases use the changed expressions and variables with no `repo`, so `test_the_expr_of_each_case_is_the_query_of_its_target` (`tests/prometheus/test_dashboard_queries.py:193`) compares them with the changed panels. Three outcomes give panel 46 a top entity, a second entity and an Other sum. The cases are needed because the fixture holds no webhook case today; without them, the changed panels would have no evaluation and the fixture would not prove that the selectors return data.

3. **Add `positive_labels` to `SeriesSelector`.** `_record_selector` (`src/devops_cli/prometheus/promql.py:268`) already groups the tokens of each matcher. It SHALL record the label name in `positive_labels` when the matcher operator is `=` or `=~` and the name is not `__name__`, and SHALL leave out `!=` and `!~`. `labels` keeps every label name, so the unbounded-label rule keeps its behavior. The live rule needs the label names of one selector, and `positive_matched_labels` gives the labels of the whole expression, so it cannot attribute a label to the selector that holds it. A second parse in the linter would duplicate the parser.

4. **Add `PrometheusClient.label_names(selector, *, start)`.** The method sends one `GET /api/v1/labels` through `_get_json` with `match[]` set to `selector` and `start` set to `start`, and returns the strings of the `data` list. It raises the same errors as `query` and `query_range`, so the command gets the existing retry policy and egress check. The `/api/v1/series` endpoint would return every series and make the rule merge their label sets; the label names endpoint returns the names in one answer. A new HTTP client in the linter would duplicate the egress check, the retry policy and the JSON error handling of `_get_json`.

5. **Put the live rule in `lint_dashboard`, behind an optional `label_names` callable.** `lint_dashboard`, `lint_dashboard_file` and `lint_dashboard_files` take `label_names: Callable[[str], frozenset[str] | None] | None = None`. When it is given, the rule walks the selectors of each Prometheus target, keeps the selectors whose metric starts with `devops_cli_`, calls `label_names(metric)` once for each distinct metric in a local cache, and adds one error for each label in `positive_labels` that the answer does not hold. An answer of `None` means that the metric is not checked, and the rule adds no finding for it; a dry run uses this answer. The finding names the dashboard uid, the panel title, the metric and the label. The linter sends no request itself, so a unit test can give a fake callable, and the command builds the callable over the client. A standalone command would duplicate the dashboard discovery and the finding format. pint cannot read dashboard JSON.

6. **The command is `request-plan`, and it opens the client only for a live, non-dry run.** A dry run SHALL send no external request, a read included, and SHALL print the requests that a real run would send (rule DR1, `docs/SERVICE_PATTERNS.md:155` and `ARCHITECTURE.md:172`). The command sends `GET /api/v1/labels` reads under `--live`, so the class `no-external-request` is wrong for it, and a command of that class declares no `--dry-run`, so the form `--live --dry-run` would be a usage error (`Error: No such option: --dry-run`). `dashboards_lint` therefore changes its class to `request-plan` (`@dry_run_class("request-plan")`) and declares `--dry-run` as `devops prometheus query` does (`src/devops_cli/commands/prometheus.py:136-139`). It gains `--live`.
   - Under `--live` with `--dry-run`, or with `DEVOPS_CLI_DRY_RUN=true` (`dry_run or is_dry_run()`), the command lints the local files, gives `lint_dashboard_files` a recording callable that returns `None`, and prints the plan with `render_request_plan("devops grafana dashboards lint", ...)`: one `GET <base>/api/v1/labels?match[]=<metric>&start=<start>` for each distinct `devops_cli_` metric, in the order of first use. It sends no request and does not read `prometheus.url` as a requirement: the base URL comes from the shared dry-run helper, which falls back to `https://prometheus.example.com`. The helper `_dry_run_base_url` of `src/devops_cli/commands/prometheus.py:95` moves unchanged to `src/devops_cli/prometheus/prometheus_plans.py` as `dry_run_base_url`, and both commands call it. A new `plan_prometheus_labels(base_url, selector, start)` in the same file builds one `PlannedRequest`.
   - Under `--live` without a dry run, the command loads `prometheus.url`; when it is empty, it prints `MESSAGES.prometheus.url_not_configured` and exits 1, as `_base_url` of `src/devops_cli/commands/prometheus.py:65` does. It otherwise builds the base URL with `service_base_url`, opens `PrometheusClient` at `configured_level(settings.ai)`, and gives `lint_dashboard_files` a callable that computes `start` once as 7 days before now and calls `client.label_names(metric, start=start)`.
   - Without `--live`, with or without a dry run, the command passes no callable, sends no request and prints no plan.
   - A Typer usage error with exit 2 for a missing URL would report a configuration fault as a malformed command line, and a warning that skips the rule would hide the misconfiguration.

7. **Document the rule in `k8s/README.md` and regenerate the command pages.** The Dashboards section (`k8s/README.md:309-318`) gains one bullet for the live label rule. The test `test_k8s_readme_documents_dashboard_lint_rules_and_unbounded_labels` (`tests/grafana/test_grafana_dashboards.py:907`) gains the term of the new rule. `uv run devops docs generate` writes `docs/commands/grafana.md` from the new options and their help strings. `docs/CLI_REFERENCE.md` holds one row for the group `devops grafana dashboards` and no row or option of `dashboards lint`, so it does not change. Hand editing a generated page would be overwritten by the next generation.

## Rejected alternatives

- **Remove the historical `indicator` series from the first fixture group.** The issue's acceptance criterion is that the input series carry no `repo`, and the indicator series model the pre-#4701 shape (`tests/fixtures/dashboard_queries/project-metrics.yaml:8-9`). Removing them would delete coverage that this issue does not ask to delete, and the expected samples already carry only `job` and `service`.
- **Remove `repo` from only the first selector of each webhook panel.** The 4 webhook expressions of panels 46 and 61 (`roadmap-service-telemetry.json:149`, `:1146`, `:1155`, `:1164`) hold 10 selectors, and each selector reads the same metric. A partial removal would leave a blank target and make the panel disagree with itself.
- **Reuse `positive_matched_labels` for the live rule.** It returns the labels of the whole expression (`src/devops_cli/prometheus/promql.py:452-475`), so a label of one selector would be reported against every metric of the target, and a negative matcher would be included. The rule needs one selector's positive labels.
- **Read `/api/v1/series` instead of `/api/v1/labels`.** The series endpoint returns every series, so the rule must merge the label sets of the response. The labels endpoint returns the names in one answer, which is the data the rule compares.
- **Open a second HTTP client in the linter.** `_get_json` (`src/devops_cli/prometheus/client.py:171`) already applies the egress check, the retry policy and the JSON error handling. A second client would duplicate them.
- **Add a standalone `devops grafana dashboards lint-labels` command.** It would duplicate `lint_dashboard_files` (`src/devops_cli/grafana/linter.py:826`) and the finding format, and a dashboard would need two commands to pass.
- **Use pint over exported rules of the dashboards.** The panels are dashboard JSON, and the repository runs pint offline over one rules file (`.pre-commit-config.yaml:329-336`). pint reads no dashboard JSON.
- **Report a Typer usage error with exit 2 when `prometheus.url` is not set.** The setting is configuration, not a malformed command line. `devops prometheus query` reports the same setting with exit 1 and the shared message (`src/devops_cli/commands/prometheus.py:65-72`).
- **Skip the live rule with a warning when `prometheus.url` is not set.** A silent skip reports a clean lint with no live check, which hides the misconfiguration that this change is meant to expose.
- **Hand edit `docs/commands/grafana.md`.** The page is generated (`docs/commands/grafana.md:3`), and `uv run devops docs check` would fail on the next run.
- **Keep the class `no-external-request` for a command that sends reads under `--live`.** The class says that a dry run needs no plan, but the real run sends requests. The command would declare no `--dry-run`, the form `--live --dry-run` would be a usage error, and the test would have to set `DEVOPS_CLI_DRY_RUN=true` to hide it. Rule DR1 gives a dry run that prints the planned requests, a read included.
- **Keep `no-external-request` and make `--live` refuse a dry run.** It would still declare no `--dry-run`, and an agent could not see the requests of a live lint before it sends them.

## Risks / Trade-offs

- **The live rule sends one request for each `devops_cli_` metric of a dashboard, and a large dashboard holds many.** → The linter caches each metric, so a metric that several panels select costs one request, and the rule reads only the metrics of the dashboards given to the command.
- **A label that exists only on an older series in the 7-day window gives no finding.** → The window is the issue's choice; a label that no series held in 7 days is the defect that the four panels show. A wider window costs a larger answer and finds no more of the four panels.
- **A metric that Prometheus has not scraped in the window returns no label names, so the rule reports nothing.** → This is the issue's "A metric with no series in the window gets no finding" case. The metric is new or absent, not a panel that filters on a label it never has.
- **The live lint needs `prometheus.url`, and the test suite fakes the HTTP transport.** → The command tests use the `web` fake and the `config` fixture, so the suite reaches no network. The live census on the product dashboards is a separate verification step that needs a configured Prometheus.

## Open Questions

- The count of 4 affected panels is the issue's live scan of 2026-12-09. This checkout has no live Prometheus, so the count is unverified here. The implementer runs `uv run devops grafana dashboards lint --live k8s/devops/dashboards` before the panel fixes; it must name panels 22, 23, 46 and 61 and no other. If it names another panel, the implementer decides that panel as removed, restricted or allowlisted with a reason, or names a follow-up issue.
