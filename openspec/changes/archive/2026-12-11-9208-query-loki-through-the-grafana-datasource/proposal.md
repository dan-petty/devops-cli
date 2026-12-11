# Proposal

## Why

`devops k8s logs -q` stops at once on a workstation where `loki.url` is not set, although `grafana.url` is
set and that Grafana reaches Loki (#9208). The repro of 2026-12-09 ends with
``kubectl fallback requires a pod or pod label selector; set `loki.url` or pass `--loki-url`.``, and the
`k8s logs` subcommand shows 16.5 errors and 0 successes in the last day. An agent may not edit the user
`config.yaml` (AGENTS.md rule 12), so the command must reach Loki through the Grafana that is already
configured.

## What Changes

- `src/devops_cli/grafana/endpoint.py` (new) holds `resolve_grafana_endpoint(settings)`. The body of
  `_client_args` (`src/devops_cli/commands/grafana.py:72-100`) moves into it: the base URL check through
  `service_base_url`, the `Content-Type` header, the token of `get_grafana_token`, and the mint of
  `get_or_mint_grafana_auth`. The function raises a `ConfigurationError` and prints nothing.
  `commands/grafana.py` keeps its message and its exit status 1: `_client_args` catches the error, prints
  its message and raises `typer.Exit(1)`.
- The same module holds `datasource_proxy_base(base_url)` and `datasource_proxy_url(base_url, uid)`, the
  one builder of the Grafana datasource proxy path `/api/datasources/proxy/uid/<uid>`.
- `GrafanaClient.loki_datasource_uid()` (`src/devops_cli/grafana/client.py`) returns the `uid` of the one
  datasource of type `loki` of the existing `datasources()` answer. Zero or more than one raises a
  `ConfigurationError` whose message names `loki.url`.
- `src/devops_cli/k8s/logql.py` resolves a Loki route in this order: the option `--loki-url`, the setting
  `loki.url`, and then the Grafana datasource proxy when `grafana.url` is set. The Grafana route is
  `<grafana.url>/api/datasources/proxy/uid/<uid>`, carries the Grafana auth header, and dials at the
  egress level of `devops grafana` (`configured_level(settings.ai)`). The two existing Loki paths
  `/loki/api/v1/query_range` and `/loki/api/v1/query` stay the same, so no response handling changes.
- `execute_loki_query` and `query_loki_metrics` take an optional `headers` argument and an optional
  `level` argument. `execute_logql_query` and `execute_logql_metrics_query` pass the resolved route to
  them, so the metric path takes the same route as the log path.
- The kubectl fallback stays for a query whose route is unconfigured, and its error and the metric refusal
  name `loki.url`, `grafana.url` and `--loki-url`.
- `plan_k8s_logs` (`src/devops_cli/k8s/cluster_plans.py:103`) plans the same route with no request: the
  Grafana route is planned as the Grafana base URL with `/api/datasources/proxy/uid/<uid>/loki/api/v1/...`,
  where `<uid>` stands for the uid that a run looks up. A dry run sends no datasource lookup and no query.
- The help text of `--loki-url` (`src/devops_cli/commands/k8s/cluster_context.py:459-461`) names the
  Grafana route, and `uv run devops docs generate` rewrites the generated `docs/commands/k8s.md`.
- The change fits one pull request.

This change carries a spec delta. The route of a query, the error of an unconfigured query, the egress
level, the help text of an option and the MCP tool `k8s_logs` are behavior that a consumer observes, so
`k8s-logs` and `k8s-logs-metrics` change. The Grafana endpoint, its auth header and the Loki datasource uid
are a new behavior of the Grafana client that `devops k8s logs` relies on, and no spec owns them today, so
the change adds the capability `grafana-datasource-proxy`.

## Capabilities

### New Capabilities

- `grafana-datasource-proxy`: the Grafana base URL and auth header come from one function that raises a
  configuration error, the one datasource of type `loki` gives the uid, and the datasource proxy path is
  built in one place.

### Modified Capabilities

- `k8s-logs`: the requirement `The Loki address of a log query` gains the Grafana proxy as its third route;
  `Configured Loki URL resolution without a localhost default` names the unconfigured route rather than an
  unset URL; `Egress policy enforcement for Loki` gives the Grafana route the level of `devops grafana`;
  `Selector without pod or label refused` names `grafana.url` too; and `The MCP tool k8s_logs publishes no
  Loki URL` states the Grafana route of the tool. Three requirements are added: the Grafana proxy route of
  a log query, the dry-run plan of that route, and the help text of `--loki-url`.
- `k8s-logs-metrics`: the requirement `Fallback refusal` names `grafana.url` too, and a requirement is
  added for the Grafana proxy route of a metric query.

## Impact

- `src/devops_cli/grafana/endpoint.py` (new), `src/devops_cli/grafana/client.py`,
  `src/devops_cli/commands/grafana.py`, `src/devops_cli/k8s/logql.py`,
  `src/devops_cli/k8s/cluster_plans.py`, `src/devops_cli/commands/k8s/cluster_context.py`,
  `src/devops_cli/exceptions/k8s.py` and `src/devops_cli/lang/en/errors.py`.
- `tests/grafana/test_grafana_client.py` and `tests/k8s/test_loki_url_setting.py` hold the new tests.
  `tests/commands/k8s/test_k8s_logs_loki_url.py` holds the help assertion, and
  `tests/commands/k8s/test_k8s_logs_metrics.py` and `tests/commands/test_grafana.py` prove that the metric
  refusal and the Grafana command keep their behavior.
- The generated page `docs/commands/k8s.md` changes with the help text of `--loki-url`.
- The guideline `docs/guidelines/kubernetes.md` (line 153) changes, because it names `loki.url` as the only precondition of `devops k8s logs --metrics`.
- The live log pane `ui/widgets.py` needs no edit: the Grafana branch wraps the datasource error in `KubernetesLoggingError`, which the pane already catches. A new test guards it.
- No new dependency and no new setting: the change uses the configured `grafana.url`, the existing
  `GrafanaClient` and the existing Loki HTTP client.
- A `devops k8s logs` query on the Grafana route sends one more request, `GET /api/datasources`, before
  the Loki query. A direct `loki.url` or `--loki-url` route sends no such request.
- The other five modules that call `resolve_loki_url` (`src/devops_cli/commands/roadmap_eval_funnel.py`,
  `src/devops_cli/commands/roadmap_eval_grades.py`, `src/devops_cli/roadmap/steps/grade_check.py`,
  `src/devops_cli/telemetry/telemetry_plans.py`, `src/devops_cli/telemetry/usage_error_report.py`) keep
  the direct-Loki contract of that function. The issue names `devops k8s logs` as its set.

## Feasibility

The premise was confirmed against the tree of `origin/main` and the data of the issue, not against a live
cluster: this checkout holds no cluster credential and no user `config.yaml` to read.

- The failure is in the tree. `execute_logql_query` calls `resolve_loki_url` and falls back to kubectl on
  its error (`src/devops_cli/k8s/logql.py:559-563`), `resolve_loki_url` raises when `loki.url` is unset
  (`:481-490`), and `_build_kubectl_logs_cmd` refuses a selector that holds only a namespace
  (`:271-276`). The repro of 2026-12-09 in the issue body is that message.
- The Grafana side is in the tree. `GrafanaClient` reaches `/api/datasources`
  (`src/devops_cli/grafana/client.py:90-92`), `_client_args` builds its base URL and its auth header from
  `grafana.url`, `grafana.token` or the minted admin credential (`src/devops_cli/commands/grafana.py:72-100`,
  `src/devops_cli/k8s/credentials.py:456`), and `devops grafana` dials `configured_level(settings.ai)`
  (`src/devops_cli/commands/grafana.py:103-105`, `src/devops_cli/http/egress.py:67-78`).
- The proxy endpoint is the documented Grafana HTTP API route `/api/datasources/proxy/uid/:uid/*`
  (`https://github.com/grafana/grafana`, "Data source proxy" in the HTTP API reference). The alternatives
  check of 2026-12-09 in the issue body records 10 searches over that reference and gives the tool the
  verdict `in-use`. The route appends the datasource path, so `/loki/api/v1/query_range` and
  `/loki/api/v1/query` keep their answer shape and no parser changes.
- The tests prove the route offline. `tests/support/fakes/http.py` answers each request below the HTTP
  entry point and records its URL and headers, and `tests/support/config.py` writes `grafana.url` into the
  per-test config, so a test asserts the request URL, the `Authorization` header and the absence of a
  request. The two files of the change pass on the base:
  `uv run pytest -n 4 tests/k8s/test_loki_url_setting.py tests/grafana/test_grafana_client.py -q` gives
  `29 passed`.
- The set of this change is the Loki routes of `devops k8s logs`, and not the routes of the other
  `resolve_loki_url` callers. The census command
  `git grep -l 'resolve_loki_url' -- src/ | sort` names 7 files on the base: `k8s/logql.py`,
  `k8s/cluster_plans.py`, `commands/roadmap_eval_funnel.py`, `commands/roadmap_eval_grades.py`,
  `roadmap/steps/grade_check.py`, `telemetry/telemetry_plans.py` and `telemetry/usage_error_report.py`.
  Each member is decided: `k8s/logql.py` holds the new resolution and keeps `resolve_loki_url` for its
  remaining callers, `k8s/cluster_plans.py` moves to the new plan function, and the other five keep the
  direct-Loki contract as the proposal's Impact states. The Criteria of `tasks.md` repeat the census
  command, `git grep -l 'resolve_loki_url' -- src/ | sort`, and it prints those 7 files on the base.

## Existing Tool Considered

The Grafana HTTP API datasource proxy (`https://github.com/grafana/grafana`, AGPL-3.0, last activity
2026-12-09) has the verdict `in-use` in the alternatives check of the issue body. The CLI calls that HTTP
API from its own client; it copies no Grafana code, so the license of the server is no license of this
change (CONTRIBUTING.md, "Open Tools and Dependencies"). The tool covers the need:

- it reaches a Loki datasource through the configured Grafana with the Grafana auth header;
- it serves both `query_range` log reads and `query` metric reads at the paths that the CLI already
  parses;
- it names the datasource by uid, which the CLI reads from `/api/datasources`.

The tool does not give the uid and has no kubectl fallback, so the change adds
`GrafanaClient.loki_datasource_uid()` and one route branch. The alternative tools were considered and
rejected with the issue: the Grafana MCP server `mcp-grafana` gives `query_loki_logs` only to an agent host
that loads it, `logcli` adds a second binary and does not find the datasource uid, and a
`kubectl port-forward` to the Loki Service needs cluster credentials and a child process per call.

No internal code is deleted. The change moves the body of `_client_args` into `grafana/endpoint.py`, and it
replaces the `try`/`except` of `plan_k8s_logs` (`src/devops_cli/k8s/cluster_plans.py:116-126`) and its two
imports (`:17-18`) with one call of the plan function of `k8s/logql.py`.
