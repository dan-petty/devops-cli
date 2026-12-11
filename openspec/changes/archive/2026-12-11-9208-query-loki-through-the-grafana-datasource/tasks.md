# Tasks

## 1. The Grafana endpoint, the proxy path and the Loki datasource uid

Kind: behavior. Reads: `src/devops_cli/commands/grafana.py:72-105`, `src/devops_cli/grafana/client.py:46-92`, `src/devops_cli/k8s/credentials.py:456`, `src/devops_cli/http/egress.py:67-78`, `src/devops_cli/exceptions/config.py`, `src/devops_cli/lang/en/errors.py`, `src/devops_cli/models/grafana.py:41-48`, `tests/grafana/test_grafana_client.py`. Changes: `src/devops_cli/grafana/endpoint.py` (new), `src/devops_cli/grafana/client.py`, `src/devops_cli/commands/grafana.py`, `src/devops_cli/lang/en/errors.py`, `tests/grafana/test_grafana_client.py`.
Adds: `GrafanaEndpoint`, `resolve_grafana_endpoint`, `datasource_proxy_base`, `datasource_proxy_url`, `GrafanaClient.loki_datasource_uid`, `ERRORS.grafana.loki_datasource_count`

- [x] 1.1 Write the failing tests in `tests/grafana/test_grafana_client.py`: `test_loki_datasource_uid_returns_the_one_loki_source` serves `/api/datasources` with one entry of `type` `loki` and uid `loki-1` beside one of `type` `prometheus`, and asserts `loki-1`; `test_loki_datasource_uid_raises_for_no_loki_source` and `test_loki_datasource_uid_raises_for_two_loki_sources` assert `ConfigurationError` whose message holds `loki.url` and the count; `test_loki_datasource_proxy_url_builds_the_uid_path` asserts `http://grafana.example.com:3000/api/datasources/proxy/uid/loki-1`, and `test_loki_datasource_proxy_base_drops_the_trailing_slash` asserts the same path from a base URL with a trailing slash, as the requirement `The datasource proxy path` writes them.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_grafana_client.py -k loki_datasource` fails on the base
- [x] 1.2 Add `loki_datasource_uid()` to `GrafanaClient` in `src/devops_cli/grafana/client.py`, add `loki_datasource_count` to the `grafana` section of `src/devops_cli/lang/en/errors.py`, and add `src/devops_cli/grafana/endpoint.py` with `GrafanaEndpoint`, `resolve_grafana_endpoint`, `datasource_proxy_base` and `datasource_proxy_url`, as the decisions ``The Grafana endpoint and the proxy path live in `src/devops_cli/grafana/` `` and `Exactly one Loki datasource` of design.md write them.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_grafana_client.py -k loki_datasource` passes
- [x] 1.3 Make `_client_args` in `src/devops_cli/commands/grafana.py` call `resolve_grafana_endpoint`, catch `ConfigurationError`, print its message with `prefix=False` and raise `typer.Exit(1)`, and leave `_client` and `_dry_run_base_url` as they are, so the command keeps its message and its exit status.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_grafana.py tests/grafana tests/commands/k8s/test_k8s_mcp_server_check.py` passes
- [x] 1.4 Regenerate the documentation for the new message and check the generated pages.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. The route of a log query and of a metric query

Kind: behavior. Reads: `src/devops_cli/k8s/logql.py:271-276`, `:355-462`, `:481-563`, `src/devops_cli/k8s/cluster_plans.py:1-142`, `src/devops_cli/exceptions/k8s.py`, `src/devops_cli/commands/k8s/cluster_context.py:476-540`, `src/devops_cli/ui/widgets.py:202-229` (read only: the live log pane keeps its `except` clauses), `tests/k8s/test_loki_url_setting.py`, `tests/ui/test_ui_widget_app_integration.py`, `tests/support/fakes/http.py`, `tests/support/fakes/dns.py`, `tests/support/config.py`. Changes: `src/devops_cli/k8s/logql.py`, `src/devops_cli/k8s/cluster_plans.py`, `src/devops_cli/exceptions/k8s.py`, `tests/k8s/test_loki_url_setting.py`, `tests/ui/test_ui_widget_app_integration.py`.
Adds: `LokiEndpoint`, `resolve_loki_endpoint`, `plan_loki_query_target`, `LokiRouteNotConfiguredError`

- [x] 2.1 Write the failing tests in `tests/k8s/test_loki_url_setting.py`, each with `grafana` in its name so that `-k grafana` selects it: `test_the_grafana_proxy_route_queries_with_the_grafana_auth_header` sets `grafana.url` to `http://grafana.example.com:3000` and the Grafana token through `env`, serves `/api/datasources` with one Loki datasource of uid `loki-1` and the Loki answer, and asserts the two request URLs, the `Authorization: Bearer <token>` header of the second and the source `loki`; `test_the_setting_wins_over_the_grafana_proxy` and `test_the_option_wins_over_the_setting_and_the_grafana_proxy` assert the single query request and that no request reaches `/api/datasources`; `test_the_grafana_proxy_route_dials_the_level_of_devops_grafana` sets `ai.allow_private_network` false and answers `192.0.2.10`, and asserts `SSRFBlockedError` with no dial, and `test_the_grafana_proxy_route_dials_a_private_address_with_the_flag` sets the flag true and asserts the dial to `192.0.2.10`; `test_the_grafana_proxy_route_errors_with_no_loki_datasource` and `test_the_grafana_proxy_route_errors_with_two_loki_datasources` assert exit status 1 and `loki.url` in the output with no query request; `test_the_grafana_proxy_route_serves_a_metric_query` asserts the request URL ends with `/api/datasources/proxy/uid/loki-1/loki/api/v1/query` and carries the header; `test_the_grafana_proxy_route_dry_run_plans_the_grafana_host_with_no_request` and `test_the_grafana_metric_route_dry_run_plans_the_instant_endpoint` assert `web.sent == []` and the planned target; `test_the_grafana_proxy_route_wraps_a_datasource_failure` serves a 5xx answer on `/api/datasources` and asserts that `execute_logql_query` raises `KubernetesLoggingError` that is not a `LokiRouteNotConfiguredError`, with the `ServiceRequestError` as its cause and with no kubectl call; `test_a_query_with_no_route_names_loki_url_and_grafana_url` runs `devops k8s logs -q '{namespace="devops"}'` with both settings unset and asserts exit status 1 and both names in the output. In `tests/ui/test_ui_widget_app_integration.py`, `test_the_live_log_source_shows_a_grafana_datasource_failure` runs `LokiLogSource` against the same 5xx answer and asserts that its first line starts with `[ERROR] Loki query failed`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_loki_url_setting.py -k grafana` fails on the base
  - Verification: `$ uv run pytest -n 4 tests/ui/test_ui_widget_app_integration.py -k grafana_datasource_failure` fails on the base
- [x] 2.2 Add `LokiRouteNotConfiguredError` to `src/devops_cli/exceptions/k8s.py`, add `LokiEndpoint`, `resolve_loki_endpoint` and `plan_loki_query_target` to `src/devops_cli/k8s/logql.py`, give `execute_loki_query` and `query_loki_metrics` the optional `headers` and `level` arguments, pass the route in `execute_logql_query` and `execute_logql_metrics_query`, wrap the `ServiceRequestError` of the datasource lookup in a `KubernetesLoggingError` inside `_grafana_loki_endpoint`, and name `grafana.url` in the kubectl refusal and in the metric refusal, as the decisions ``The route is one value, `LokiEndpoint` ``, ``execute_loki_query` and `query_loki_metrics` take `headers` and `level` ``, `A typed error separates an unconfigured route from a broken Grafana route`, `The datasource failure is wrapped, not caught in the pane` and `The messages name both settings` of design.md write them.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_loki_url_setting.py -k "grafana and not dry_run"` passes
  - Verification: `$ uv run pytest -n 4 tests/ui/test_ui_widget_app_integration.py -k grafana_datasource_failure` passes
- [x] 2.3 Make `plan_k8s_logs` in `src/devops_cli/k8s/cluster_plans.py` plan the target of `plan_loki_query_target` and `kubectl` when it gives `None`, and remove the two imports that the task replaces, so a dry run sends no datasource lookup.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_loki_url_setting.py tests/commands/k8s/test_k8s_logs_metrics.py tests/commands/k8s/test_k8s_logs_loki_url.py tests/commands/test_k8s_dry_run.py` passes
- [x] 2.4 Regenerate the documentation for the new error code and check the generated pages.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 3. The help text of --loki-url, the generated page and the guideline

Kind: behavior. Reads: `src/devops_cli/commands/k8s/cluster_context.py:459-461`, `tests/commands/k8s/test_k8s_logs_loki_url.py:79-84`, `docs/commands/k8s.md:137`, `docs/guidelines/kubernetes.md:153`. Changes: `src/devops_cli/commands/k8s/cluster_context.py`, `tests/commands/k8s/test_k8s_logs_loki_url.py`, `docs/commands/k8s.md`, `docs/guidelines/kubernetes.md`.

- [x] 3.1 Extend `test_the_help_names_the_setting` in `tests/commands/k8s/test_k8s_logs_loki_url.py` to assert that the help of `--loki-url` holds `/api/datasources/proxy/uid` and `grafana.url` beside `loki.url`, as the requirement `The help of --loki-url names the Grafana route` writes it.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_logs_loki_url.py -k help` fails on the base
- [x] 3.2 Change the help of `--loki-url` in `src/devops_cli/commands/k8s/cluster_context.py` to name the `loki.url` setting and the Grafana proxy route of `grafana.url`, then regenerate the page with `uv run devops docs generate`, so that `git diff --exit-code docs/commands/k8s.md` passes once the page is committed.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_logs_loki_url.py` passes
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
- [x] 3.3 Change the sentence at `docs/guidelines/kubernetes.md:153` so that the precondition of `devops k8s logs --metrics` names the three routes: `--loki-url`, `loki.url`, or `grafana.url` with a Loki datasource in that Grafana. The old text names `loki.url` as the only precondition.
  - Verification: `$ grep -n 'grafana.url' docs/guidelines/kubernetes.md` prints the changed line

## 4. The whole change passes the checks of the repository

Kind: other. Reads: `Makefile`, `CONTRIBUTING.md`, `AGENTS.md`. Changes: none.

- [x] 4.1 Run the lint target of the repository and the tests of the packages that the change touches.
  - Verification: `$ make lint`
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_loki_url_setting.py tests/grafana/test_grafana_client.py tests/commands/k8s/test_k8s_logs_metrics.py tests/commands/k8s/test_k8s_logs_loki_url.py tests/commands/test_grafana.py`

## Criteria

- Group 1: `uv run pytest -n 4 tests/grafana -k loki_datasource` passes, and `devops grafana datasources list` with no
  `grafana.url` still exits with status 1 and prints the message that names `grafana.url`.
- Group 2: `uv run pytest -n 4 tests/k8s/test_loki_url_setting.py -k grafana` passes, and a query with `grafana.url` set
  and `loki.url` unset sends `GET /api/datasources` and then
  `GET /api/datasources/proxy/uid/<uid>/loki/api/v1/query_range` with the Grafana `Authorization` header.
- Group 2 also: `git grep -l 'resolve_loki_url' -- src/ | sort` prints the 6 files that keep the direct-Loki
  contract, and `src/devops_cli/k8s/cluster_plans.py` is not one of them.
- Group 2 also: the five call sites of `execute_loki_query` and the nine of `query_loki_metrics` that are outside
  `src/devops_cli/k8s/logql.py` keep their behavior, because both arguments are optional
  (`git grep -n 'execute_loki_query(' -- src/` prints 7 lines: the definition, the one call in `k8s/logql.py` and the
  5 outside calls; `git grep -n 'query_loki_metrics(' -- src/` prints 11 lines: the definition, the one call in
  `k8s/logql.py` and the 9 outside calls; both counts stay the same after the change).
- Group 3: `uv run devops docs check` passes, the help of `--loki-url` names `loki.url` and the Grafana proxy route, and `docs/guidelines/kubernetes.md` names `grafana.url` as a route of `devops k8s logs --metrics`.
- The whole change: `make lint` exits 0 with no finding.
- The plan: `uv run devops openspec validate 9208-query-loki-through-the-grafana-datasource --strict` reports no
  finding.

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 9208-query-loki-through-the-grafana-datasource` in the last commit of the pull request that closes #9208, after each task above is ticked, because the wrapper stops while a task is unticked (`src/devops_cli/openspec/archive.py`).
- Pending a person: merge the pull request after each check passes. Only a person merges a pull request outside homelab (AGENTS.md).
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
- Pending an agent: after the merge, take the first `Release` run whose publish job passes, then run `uv run devops k8s logs -q '{namespace="devops"}' --limit 1` on a workstation with `grafana.url` set and `loki.url` unset, at the earliest on the day of that release and at the latest 7 days after it, within the retention window of Loki, and post one comment on #9208 with the exit status and the one log line, or the output that the command printed instead.
- Pending an agent: at least 7 days and at most 14 days after that release, run `uv run devops prometheus query 'sum by (status) (histogram_count(increase(devops_cli_subcommand_duration_seconds{job="devops-cli",sub_command="k8s logs"}[7d])))'` within the retention window of the metric, and post one comment on #9208 with the two series, where the errors are fewer than the successes.
