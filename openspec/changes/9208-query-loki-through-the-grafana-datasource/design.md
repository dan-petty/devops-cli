# Design

## Context

See `proposal.md` - Why for the failure and the numbers of the issue.

The route of a log query is decided in `k8s/logql.py` today, and nothing there knows Grafana:

- `resolve_loki_url` (`src/devops_cli/k8s/logql.py:481-490`) returns the option, else `loki.url`, else
  raises `KubernetesLoggingError` naming `loki.url`. Fifteen lines of seven files name it, and five of those
  files are outside `k8s/` (`git grep -c 'resolve_loki_url' -- src/`).
- `execute_logql_query` (`:559-563`) catches that error and calls `execute_kubectl_logql`, whose
  `_build_kubectl_logs_cmd` refuses a selector that holds only a namespace (`:271-276`). That refusal is
  the message of the issue.
- `execute_logql_metrics_query` (`:493-508`) turns the same error into "The kubectl fallback cannot run a
  LogQL metric query".

The two HTTP calls take a bare URL and no header: `execute_loki_query` (`:355-433`) sends
`GET {url}/loki/api/v1/query_range` with a client at `EgressLevel.PRIVATE` (`:387`), and
`query_loki_metrics` (`:436-462`) sends `GET {url}/loki/api/v1/query` with the service retry policy at the
same level (`:451-453`).

The Grafana side is complete but reachable only from the command module:

- `GrafanaClient(base_url, headers, level)` (`src/devops_cli/grafana/client.py:46-67`) sends each request
  with its headers, and `datasources()` returns the raw `/api/datasources` answer (`:90-92`).
- `_client_args` (`src/devops_cli/commands/grafana.py:72-100`) builds the base URL through
  `service_base_url`, the `Content-Type` header, the `Authorization` header from `get_grafana_token` or
  from `get_or_mint_grafana_auth` (`src/devops_cli/k8s/credentials.py:456`), and ends the command with
  `typer.Exit(1)` on a fault.
- `_client` (`src/devops_cli/commands/grafana.py:103-105`) dials `configured_level(settings.ai)`
  (`src/devops_cli/http/egress.py:67-78`): loopback and public addresses, and private addresses only when
  `ai.allow_private_network` is true.
- `plan_k8s_logs` (`src/devops_cli/k8s/cluster_plans.py:103-142`) resolves the URL itself and plans
  `kubectl` on its error. The module promises "A dry run makes zero external requests" (`:3`).

The tests double the HTTP entry point, not the client: `tests/support/fakes/http.py` records the method,
the URL and the headers of each request, and `tests/support/config.py` writes `grafana.url` into the
per-test config.

## Goals / Non-Goals

**Goals:**

- One resolution that the log query, the metric query and the dry-run plan share, so the plan and the run
  cannot disagree.
- No new setting, no new dependency and no change of the Loki answer parsing.
- A fault of the configured Grafana ends the command with its cause, and not with the kubectl message.
- The direct routes keep their behavior, including the private egress level and the kubectl fallback of a
  query whose route is unconfigured.

**Non-Goals:**

- The routes of the other five modules that call `resolve_loki_url` (the census of `proposal.md` -
  Feasibility).
- A cache of the datasource uid, and a setting that names the Loki datasource.
- The response parsing of `execute_loki_query` and of `query_loki_metrics`.
- The other commands of `devops grafana`.

## Decisions

### The route is one value, `LokiEndpoint`

`src/devops_cli/k8s/logql.py` gains

```python
@dataclass(frozen=True)
class LokiEndpoint:
    base_url: str
    headers: dict[str, str]
    level: EgressLevel
```

and `resolve_loki_endpoint(loki_url: str | None = None) -> LokiEndpoint`:

1. the option `--loki-url`: `LokiEndpoint(loki_url, {}, EgressLevel.PRIVATE)`;
2. the setting `loki.url`: the same with the setting's value;
3. `grafana.url` set: the Grafana endpoint of `grafana/endpoint.py`, the uid of
   `GrafanaClient.loki_datasource_uid()`, and `datasource_proxy_url(base, uid)`, with the headers and the
   level of that endpoint;
4. else `LokiRouteNotConfiguredError`.

Steps 1 and 2 stay in `resolve_loki_url`, and `resolve_loki_endpoint` calls it and catches
`LokiRouteNotConfiguredError`, so "the option, then the setting" keeps one owner. The Grafana branch is one
private helper, `_grafana_loki_endpoint(settings)`: it calls `resolve_grafana_endpoint`, opens one
`GrafanaClient` in a `with` block for `loki_datasource_uid()`, and builds the route with
`datasource_proxy_url`. The level is part of the value because it is a property of the destination: the
Loki URL keeps the private level (`:387`, `:451`), and the Grafana proxy takes the level of
`devops grafana`.

### `execute_loki_query` and `query_loki_metrics` take `headers` and `level`

Both gain `headers: Mapping[str, str] | None = None` and `level: EgressLevel = EgressLevel.PRIVATE`, and
give the headers to `client.get(...)` and the level to `http_client(...)`. The defaults keep the other call
sites as they are: `execute_loki_query` has five of them outside `k8s/logql.py`
(`roadmap/plan_outcome.py:397`, `roadmap/judge_verdict.py:316`, `roadmap/project_review/sre.py:331`,
`roadmap/version_compare.py:168`, `telemetry/usage_error_report.py:284`), and `query_loki_metrics` has
nine (`roadmap/steps/grade_check.py:524-546`, `roadmap/job_funnel.py:887`,
`roadmap/project_review/self_improvement.py:215`, `roadmap/project_review/readers.py:309`,
`roadmap/job_grade_report.py:2119`, `:2163`). The paths, the parameters and the parsing do not change, so
`LokiEndpoint.base_url` is the only thing those calls need.

### The Grafana endpoint and the proxy path live in `src/devops_cli/grafana/`

`src/devops_cli/grafana/endpoint.py` (new) holds three things:

- `GrafanaEndpoint(base_url, headers, level)` and `resolve_grafana_endpoint(settings)`, which is the body
  of `_client_args` (`commands/grafana.py:72-100`) with the two `typer.Exit` replaced by one
  `ConfigurationError`. `commands/grafana.py::_client_args` calls it, catches `ConfigurationError`, prints
  the message with `prefix=False` and raises `typer.Exit(1)`, so the command keeps its output and its exit
  status. `_client` (`:103-105`) stays as it is.
- `datasource_proxy_base(base_url)` gives `<base>/api/datasources/proxy/uid`, and
  `datasource_proxy_url(base_url, uid)` gives `<base>/api/datasources/proxy/uid/<uid>`. The uid is quoted
  with `urllib.parse.quote(uid, safe="")`, as `GrafanaClient.dashboard` quotes its uid
  (`grafana/client.py:79`). The run and the dry-run plan both read this one builder.
- Nothing else: the module prints nothing and opens no client.

`GrafanaClient.loki_datasource_uid()` (`grafana/client.py`) reads `datasources()` and returns the `uid` of
the entry whose `type` is `loki`. It raises `ConfigurationError` with a message from
`ERRORS.grafana.loki_datasource_count` (`src/devops_cli/lang/en/errors.py`) that names `loki.url` when the
count is not one. The raw `uid` comes from the answer: `GrafanaDatasource` (`models/grafana.py:41-48`)
models no `uid` today, and the client returns raw dictionaries as `dashboard()` does (`:77-79`).

### A typed error separates an unconfigured route from a broken Grafana route

`LokiRouteNotConfiguredError(KubernetesLoggingError)` joins `src/devops_cli/exceptions/k8s.py` with
`error_code = "K8S_LOKI_ROUTE_NOT_CONFIGURED"`. `resolve_loki_url` raises it, `execute_logql_query` catches
that class only (`:559-563` today catches the parent), and `plan_loki_query_target` returns `None` for it.
A `ConfigurationError` of the uid lookup or of the Grafana URL, and a `KubernetesLoggingError` that wraps the
`ServiceRequestError` of the datasource request (next decision), therefore reach the user with their cause,
and the CLI wrapper of `new_typer` reports each `DevOpsCLIError` with its own exit status.

### The datasource failure is wrapped, not caught in the pane

A Grafana outage or an HTTP error on `/api/datasources` raises `ServiceRequestError` (`grafana/client.py:6`).
That class is not a `KubernetesLoggingError`, a `ValueError`, an `OSError` or a `RuntimeError`, so the two
`except` clauses of the live log pane (`ui/widgets.py:211`, `:230`) would not catch it, and the pane
generator would crash instead of yielding an `[ERROR] Loki query failed` line. Two fixes exist: add
`ServiceRequestError` to both clauses, or wrap it in `_grafana_loki_endpoint`. The plan takes the wrap:
it is one `except ServiceRequestError as exc: raise KubernetesLoggingError(...) from exc` around the one
lookup, in a file that the plan already changes, and it covers every caller of `execute_logql_query` at once.
The pane clauses cost two edits in `ui/widgets.py` and cover that one caller only. The message of the wrap
holds the text of the cause, so the HTTP status, the attempts and the hint stay visible. The wrap is a plain
`KubernetesLoggingError`, not a `LokiRouteNotConfiguredError`, so `execute_logql_query` does not fall back to
`kubectl` for it. `ui/widgets.py` is read only in this change; a test of `LokiLogSource` guards the pane.

### The dry-run plan resolves no uid

`plan_loki_query_target(loki_url, *, metrics=False) -> str | None` in `k8s/logql.py` gives the target of the
query that a run would send, from the settings only:

- the option or the setting: `{url}/loki/api/v1/{path}`;
- `grafana.url`: `{datasource_proxy_base(base)}/<uid>/loki/api/v1/{path}`, with the literal `<uid>` in place
  of the uid that a run looks up;
- neither: `None`.

`path` is `query_range` for a log query and `query` for a metric query, as `execute_loki_query` (`:369`) and
`query_loki_metrics` (`:449`) build it. `plan_k8s_logs` calls it and plans `kubectl` when it gives `None`,
so `cluster_plans.py` no longer imports `resolve_loki_url` or `KubernetesLoggingError` (`:17-18`).

### The Grafana route dials the level of `devops grafana`

`configured_level(settings.ai)` (`http/egress.py:67-78`) is the level that `_client`
(`commands/grafana.py:105`) gives `GrafanaClient`, and the requirement "The Grafana, Prometheus and Argo CD
clients dial at the configured level" (`openspec/specs/configured-service-urls/spec.md`) states it for
`grafana.url`. `EgressLevel.PRIVATE` admits every address that is not a cloud metadata address
(`http/egress.py:63`, `:148`), so it would stop `ai.allow_private_network` from gating the Grafana route.

### Exactly one Loki datasource

A Grafana that holds one Loki datasource gives one uid with no guess. The error names `loki.url` because
that is the escape that needs no edit of the Grafana: the operator sets `loki.url` or passes `--loki-url`.

### The messages name both settings

`_build_kubectl_logs_cmd` (`:271-276`) and `execute_logql_metrics_query` (`:493-508`) name `loki.url`,
`grafana.url` and `--loki-url`, so a reader of a failed query learns both routes.

## Rejected alternatives

- **The Grafana proxy before `loki.url`.** Rejected: `resolve_loki_url` (`k8s/logql.py:481-490`) makes the
  setting the second route today, and `tests/k8s/test_loki_url_setting.py:51-62` asserts that the setting's
  host is dialled when no option is given. The reorder would send a query to Grafana while a direct Loki
  answers.
- **Require `loki.url` and change no code.** Rejected: the repro of 2026-12-09 in the issue body ends with
  the kubectl message, `devops config get loki.url` prints `(not set)`, and an agent may not edit the user
  `config.yaml` (AGENTS.md rule 12).
- **Copy the `_client_args` body into `k8s/logql.py`.** Rejected: it holds the token rules and the mint
  fallback (`commands/grafana.py:88-100`, `k8s/credentials.py:456`), so a second copy would drift from the
  one that `devops grafana` uses.
- **Import `devops_cli.commands.grafana` from `k8s/logql.py`.** Rejected: `commands/grafana.py:55` builds
  the Typer app at import time (`app = new_typer(...)`), so a library import would build the command tree,
  and `_client_args` ends with `typer.Exit` (`:82`, `:87`), which a library function must not raise.
- **Fall back to kubectl on any Grafana error.** Rejected: `_build_kubectl_logs_cmd` (`:271-276`) refuses a
  namespace-only selector, so the fallback would replace the cause (two Loki datasources, a refused
  address) with that message, which is the failure that the issue reports.
- **Use the `isDefault` datasource as the Loki.** Rejected: `GrafanaDatasource` models `isDefault`
  (`models/grafana.py:47`), but a Grafana commonly marks a Prometheus datasource default, so a Loki default
  need not exist, and two Loki sources would still be ambiguous.
- **Use the first datasource of type `loki`.** Rejected: `datasources()` returns the answer in the server's
  order (`grafana/client.py:90-92`), so a second Loki datasource would silently change which Loki the
  command reads.
- **Add a setting that names the Loki datasource.** Rejected: only a person edits the user `config.yaml`
  (AGENTS.md rule 12), so an agent could not use the fix that the change exists for.
- **Look up the uid under `--dry-run`.** Rejected: it sends a Grafana request, against the promise of
  `k8s/cluster_plans.py:3` that a dry run makes zero external requests, and the plan of a run that would
  fail its lookup would look correct.
- **Cache the uid in the settings or in a module variable.** Rejected: `GrafanaClient` lives for one `with`
  block (`grafana/client.py:55-67`), so a cache saves nothing inside one query, and it would hide a
  datasource that a person removes or adds.

## Risks / Trade-offs

- The Grafana route sends one more request per query (`GET /api/datasources`) before the Loki request. It is
  one read of a few kilobytes against the Grafana that answers the query anyway, and the direct routes send
  none.
- A Grafana that is down on a workstation with `grafana.url` set now ends the command instead of using
  `kubectl`. The message names `grafana.url`, the HTTP status or the network error, the attempts and the
  hint of `service_error` (`http/retry.py`), and the operator can pass `--loki-url`.
- The proxy path `/api/datasources/proxy/uid/:uid` needs a Grafana 9 or later. An older server answers 404,
  and the error names the path, so the cause is visible.
- The uid lookup runs one request for each query, so the live log pane of the TUI repeats it on each
  refresh (`ui/widgets.py:202`, `:220`). A failed first query shows an `[ERROR]` line because of the wrap.
  A failed refresh ends the pane with no line, as a failed refresh does today. `GrafanaClient` opens and
  closes one client per lookup (`:55-67`), so the cost is one more connection per query.
- A Grafana that holds two Loki datasources stops the command. The error names `loki.url`, and the owner
  chooses the route.
- The two new keyword arguments of `execute_loki_query` and `query_loki_metrics` are optional, so the five
  call sites of the first and the nine of the second that are outside the route keep their behavior with no
  edit.

## Migration Plan

None. The change adds no setting, no config key and no cluster object, and no run reads a new file. A
workstation keeps `loki.url` and `--loki-url` as they are, and a query with neither and no `grafana.url`
falls back to `kubectl logs` as before.

Rollback: revert the commit. A query then stops with the kubectl message of the issue again, and no state
outside the tree changes.

## Open Questions

- Whether the workstation Grafana holds exactly one datasource of type `loki` is unverified in this run:
  the checkout holds no cluster credential and no user `config.yaml`. A second Loki datasource makes the
  first live run stop with the configuration error that names `loki.url`, and the owner then sets
  `loki.url` or removes one datasource. No spec, decision or task changes with the answer.
