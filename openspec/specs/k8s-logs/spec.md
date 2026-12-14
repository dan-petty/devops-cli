# k8s-logs Specification

## Purpose
Retrieves Kubernetes pod and cluster logs via direct LogQL queries to Loki or native kubectl log streaming.

## Requirements

### Requirement: Direct LogQL passthrough to Loki
`devops k8s logs` SHALL send the user LogQL query to the Loki query endpoint byte for byte without rewriting or dropping matchers. It SHALL pass `since`, `limit`, and `direction` directly as HTTP query parameters.

#### Scenario: LogQL query with regex matcher sent to Loki
- **WHEN** the user executes `devops k8s logs '{app=~"api.*"} |= "error"'` against Loki
- **THEN** the exact query string `{app=~"api.*"} |= "error"` is sent to `/loki/api/v1/query_range`

#### Scenario: Duration parameter passed to Loki unchanged
- **WHEN** the user executes `devops k8s logs '{app="web"}' --since 1h30m`
- **THEN** the request parameter `since` sent to Loki is `1h30m`

### Requirement: Namespace selector validation
When `--namespace` is specified, `devops k8s logs` SHALL require the query stream selector to contain a matching namespace. If the query selector lacks a namespace, the command SHALL fail before sending any request and print the suggested selector.

#### Scenario: Missing namespace in query selector
- **WHEN** the user runs `devops k8s logs '{app="api"}' --namespace prod`
- **THEN** the command fails before any network request and prints that the query selector lacks namespace 'prod' and suggests `{app="api", namespace="prod"}`

#### Scenario: Matching namespace in query selector
- **WHEN** the user runs `devops k8s logs '{app="api", namespace="prod"}' --namespace prod`
- **THEN** the query is sent to Loki byte for byte

#### Scenario: Conflicting namespace in query selector
- **WHEN** the user runs `devops k8s logs '{app="api", namespace="dev"}' --namespace prod`
- **THEN** the command raises a conflicting namespace error before any network request

### Requirement: Egress policy enforcement for Loki

A request to a Loki URL SHALL be issued through the HTTP entry point at the private egress level. A request to the Grafana datasource proxy SHALL be issued through the same entry point at the level that `devops grafana` uses, which is loopback and public addresses, and private addresses only when `ai.allow_private_network` is true.

#### Scenario: Loki connection uses private egress level
- **WHEN** `devops k8s logs` executes a query against a Loki URL
- **THEN** the HTTP request is dispatched through the entry point client at `EgressLevel.PRIVATE`

#### Scenario: The Grafana proxy refuses a private address without the flag
- **WHEN** `grafana.url` is `http://grafana.example.com:3000`, `loki.url` is unset, `ai.allow_private_network` is false, and `grafana.example.com` answers `192.0.2.10`
- **THEN** the query raises `SSRFBlockedError` and the socket gets no dial

#### Scenario: The Grafana proxy dials a private address with the flag
- **WHEN** `grafana.url` is `http://grafana.example.com:3000`, `loki.url` is unset, `ai.allow_private_network` is true, and `grafana.example.com` answers `192.0.2.10`
- **THEN** the socket dials `192.0.2.10`

### Requirement: Kubectl fallback validation and execution
When Loki is unavailable, the fallback logging engine SHALL support only queries with equality label matchers and substring filters (`|=`). It SHALL run `kubectl logs` with `-l <selector>`. Queries containing non-equality matchers, pipeline format stages, or label filters SHALL be refused with an error referencing `loki.url`.

#### Scenario: Fallback runs kubectl logs with label selector
- **WHEN** Loki is unreachable and the user executes `{app="api"} |= "error"`
- **THEN** the fallback invokes `kubectl logs` with `-l app=api` and filters lines containing `error`

#### Scenario: Fallback refuses regex matcher
- **WHEN** Loki is unreachable and the query contains `{app=~"api.*"}`
- **THEN** the fallback raises an error mentioning `loki.url`

#### Scenario: Fallback refuses not-equal matcher
- **WHEN** Loki is unreachable and the query contains `{app!="api"}` or `!= "error"`
- **THEN** the fallback raises an error mentioning `loki.url`

#### Scenario: Fallback refuses label filter
- **WHEN** Loki is unreachable and the query contains `| level="error"`
- **THEN** the fallback raises an error mentioning `loki.url`

#### Scenario: Fallback refuses json pipeline
- **WHEN** Loki is unreachable and the query contains `| json`
- **THEN** the fallback raises an error mentioning `loki.url`

### Requirement: The Loki client looks up its host one time for each query
A Loki query SHALL resolve the host of the Loki URL one time, at the connect, and SHALL make no lookup before it. A Loki URL whose scheme is not `http` or `https` SHALL fail with no lookup.

#### Scenario: One Loki query
- **WHEN** a LogQL query runs against `http://example.com:3100`
- **THEN** `example.com` is looked up one time, and the socket gets the address of that lookup

#### Scenario: A Loki URL that is not HTTP
- **WHEN** a LogQL query runs against `ftp://example.com:3100`
- **THEN** the query fails with `httpx2.UnsupportedProtocol` and `example.com` is not looked up

### Requirement: The MCP tool k8s_logs publishes no Loki URL

The MCP tool `k8s_logs` of the stdio server SHALL publish `pod`, `query_arg`, `query`, `container`, `namespace`, `follow`, `tail`, `limit`, `since` and `dry_run`, and no `loki_url`. Its LogQL query SHALL go to the configured Loki (`loki.url`), else through the Grafana datasource proxy of `grafana.url`, else fall back to `kubectl logs`. The path SHALL be `/loki/api/v1/query_range`. A call that gives `loki_url` SHALL fail and send no request, and `devops k8s logs` SHALL keep `--loki-url`.

#### Scenario: The tool schema
- **WHEN** an MCP client lists the tools of the stdio server
- **THEN** `k8s_logs` publishes `pod`, `query_arg`, `query`, `container`, `namespace`, `follow`, `tail`, `limit`, `since` and `dry_run`, and no `loki_url`

#### Scenario: A call that gives a Loki URL
- **WHEN** a client of the stdio server calls `k8s_logs` with `loki_url` set to a loopback URL, or to a URL whose host answers a private address
- **THEN** the call fails and the socket gets no dial to that host
- **AND** the error holds no text from an answer of that host

#### Scenario: The default Loki
- **WHEN** a client of the stdio server calls `k8s_logs` with a LogQL query and no `loki_url`, and `loki.url` and `grafana.url` are not set
- **THEN** the tool falls back to `kubectl logs` and sends no HTTP request to `localhost:3100`

#### Scenario: A configured Loki
- **WHEN** a client of the stdio server calls `k8s_logs` with a LogQL query and no `loki_url`, and `loki.url` is `http://example.com:3100`
- **THEN** the tool sends `GET /loki/api/v1/query_range` with the query to `example.com` on port 3100

#### Scenario: A configured Loki and a call that gives a Loki URL
- **WHEN** `loki.url` is `http://example.com:3100` and a client of the stdio server calls `k8s_logs` with `loki_url` set to `http://127.0.0.1:3100`
- **THEN** the call fails and the socket gets no dial

#### Scenario: The command keeps its URL option
- **WHEN** `loki.url` is not set and `devops k8s logs '{app="web"}' --loki-url http://example.com:3100` runs
- **THEN** the command sends `GET /loki/api/v1/query_range` with the query to `example.com` on port 3100

### Requirement: The Loki address of a log query

A log query SHALL go to the first of these that is set: the option `--loki-url`, the setting `loki.url`, and then the Grafana datasource proxy of `grafana.url`. It SHALL fall back to `kubectl logs` with no HTTP request when none of the three is set. `devops k8s logs`, its `--dry-run` plan, the live log pane and the MCP tool `k8s_logs` SHALL use this route.

#### Scenario: The setting names the Loki
- **WHEN** `loki.url` is `http://example.com:3100` and `devops k8s logs '{app="web"}'` runs with no `--loki-url`
- **THEN** the request is `GET /loki/api/v1/query_range` to `example.com` on port 3100

#### Scenario: The option wins over the setting
- **WHEN** `loki.url` is `http://example.com:3100` and `devops k8s logs '{app="web"}' --loki-url http://192.0.2.1:3100` runs
- **THEN** the socket gets one dial, to `192.0.2.1` on port 3100, and `example.com` is not looked up

#### Scenario: The setting wins over the Grafana proxy
- **WHEN** `loki.url` is `http://example.com:3100`, `grafana.url` is `http://grafana.example.com:3000`, and `devops k8s logs '{app="web"}'` runs with no `--loki-url`
- **THEN** the only request is `GET /loki/api/v1/query_range` to `example.com` on port 3100, and no request reaches `/api/datasources`

#### Scenario: The option wins over the setting and the Grafana proxy
- **WHEN** `--loki-url http://192.0.2.1:3100`, `loki.url` and `grafana.url` are all set
- **THEN** the only request is `GET /loki/api/v1/query_range` to `192.0.2.1` on port 3100

#### Scenario: No option and no setting
- **WHEN** `loki.url` and `grafana.url` are not set and `devops k8s logs '{app="web"}'` runs with no `--loki-url`
- **THEN** `devops k8s logs` falls back to `kubectl logs` and sends no HTTP request

#### Scenario: The dry-run plan shows the setting
- **WHEN** `loki.url` is `http://example.com:3100` and `devops k8s logs '{app="web"}' --dry-run` runs
- **THEN** the plan holds one `GET` request whose target starts with `http://example.com:3100/loki/api/v1/query_range`, and the command sends no request

#### Scenario: The setting names a loopback or private host
- **WHEN** `loki.url` is `http://example.com:3100`, `ai.allow_private_network` is false, and `example.com` answers `127.0.0.1` or `192.0.2.10`
- **THEN** the socket dials that address

#### Scenario: The setting names a cloud metadata host
- **WHEN** `loki.url` is `http://example.com:3100` and `example.com` answers `169.254.169.254`
- **THEN** the query raises `SSRFBlockedError` and the socket gets no dial

### Requirement: Configured Loki URL resolution without a localhost default

`resolve_loki_url` SHALL return the explicit `loki_url` argument when set, else `loki.url`, and SHALL raise `KubernetesLoggingError` naming `loki.url` when neither is set. `DEFAULT_LOKI_URL` SHALL NOT be defined, and `execute_loki_query` SHALL declare `loki_url` without a default value. When no route is set, `execute_logql_query` SHALL use `execute_kubectl_logql` without making an HTTP request.

#### Scenario: Kubectl fallback without a Loki URL
- **WHEN** `execute_logql_query` runs with `{app="web", namespace="devops"}` and no `loki.url` setting
- **THEN** the result has source `k8s_fallback` and no HTTP request is sent

### Requirement: stream-logs passes the output of its tool through
`devops k8s stream-logs` SHALL run stern or kubectl with `capture_output=False`, so that the lines, the colors and the errors of the tool reach the terminal of the user. `stream_multi_pod_logs` SHALL return the exit code of the tool, and SHALL capture no output.

#### Scenario: A live stream captures no output
- **WHEN** `stream_multi_pod_logs` runs with `follow=False` and the process fake answers the call with exit code 0
- **THEN** the recorded call has `capture_output` false, its timeout is `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`, and the function returns 0

### Requirement: One builder gives the argv of stream-logs to the run and to the plan
`stream_logs_argv(pod_query, namespace, container, tail, follow)` in `src/devops_cli/k8s/logs.py` SHALL build the argument list of `devops k8s stream-logs` and SHALL print nothing. It SHALL give the argv of stern when `shutil.which` finds stern, else the argv of `kubectl logs` with the label selector. `stream_multi_pod_logs` and `plan_k8s_stream_logs` SHALL both call it, and the method of the plan SHALL be `argv[0]`.

#### Scenario: The plan and the run agree
- **WHEN** `plan_k8s_stream_logs` and `stream_multi_pod_logs` build the argv for the same pod query, namespace, container, tail and follow values, with stern on `PATH` and with no stern on `PATH`
- **THEN** both give the same argument list, and the plan method is `stern` or `kubectl` from `argv[0]`

### Requirement: The fallback message names stern
`stream_multi_pod_logs` SHALL print the message that stern is not on `PATH` when `argv[0]` is not `BIN_STERN`, and it SHALL print nothing when stern gives the argv.

#### Scenario: No stern on PATH
- **WHEN** `stream_multi_pod_logs` runs with no stern on `PATH` and the process fake answers the call, and the test captures the standard output
- **THEN** the recorded argv starts with `kubectl`, the captured output names stern, and the plan of the same values has the same argv and the method `kubectl`

### Requirement: The follow stream stops at 8 hours
`stream_multi_pod_logs` SHALL bound the call with `_FOLLOW_TIMEOUT_SECONDS`, which is `8 * 3600.0`, when `follow` is true, and with `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS` otherwise. The help of `--follow` SHALL state the 8 hour limit.

#### Scenario: The bound of each mode
- **WHEN** `stream_multi_pod_logs` runs with `follow=True` and with `follow=False` and the process fake answers each call
- **THEN** the timeout of the first call is 28800.0 and the timeout of the second call is `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`

#### Scenario: The help names the limit
- **WHEN** the `cli` fixture runs `k8s stream-logs --help`
- **THEN** the output states that the stream stops after 8 hours

### Requirement: A stop of the stream is a logging error
`stream_multi_pod_logs` SHALL raise `KubernetesLoggingError` from a `subprocess.TimeoutExpired` of its call, and its message SHALL name the limit in seconds. `devops k8s stream-logs` SHALL print that message and SHALL exit 1. A `TimeoutExpired` SHALL NOT leave `stream_multi_pod_logs`.

#### Scenario: The follow limit becomes an error
- **WHEN** `stream_multi_pod_logs` runs with `follow=True` and the process fake raises `subprocess.TimeoutExpired`
- **THEN** `KubernetesLoggingError` is raised, its message holds `28800`, and no `TimeoutExpired` leaves the function

#### Scenario: The command reports the limit
- **WHEN** the `cli` fixture runs `k8s stream-logs test-app --follow` and the process fake raises `subprocess.TimeoutExpired`
- **THEN** the exit code is 1 and the output holds the message of the error

### Requirement: Kubectl failure raises
The kubectl fallback SHALL raise `KubernetesLoggingError` with the kubectl stderr in its `details` when `kubectl logs` exits with a code other than 0.

#### Scenario: Exit code 1
- **WHEN** the process fake answers the `kubectl logs` call with return code 1 and stderr `error: You must be logged in to the server`
- **THEN** `execute_kubectl_logql` raises `KubernetesLoggingError` and a value of `err.details` holds `error: You must be logged in to the server`

### Requirement: Empty stdout with stderr raises
The fallback SHALL raise `KubernetesLoggingError` with the stderr text when kubectl exits 0, writes nothing on stdout and writes a message on stderr.

#### Scenario: No resources found
- **WHEN** the process fake answers the `kubectl logs` call with return code 0, empty stdout and stderr `No resources found in devops namespace.`
- **THEN** `execute_kubectl_logql` raises `KubernetesLoggingError` and a value of `err.details` holds `No resources found in devops namespace.`

### Requirement: Selector without pod or label refused

The fallback SHALL raise `KubernetesLoggingError` before it runs kubectl when the selector has no `pod` and no label other than `namespace`.

#### Scenario: Namespace-only selector
- **WHEN** `execute_kubectl_logql` gets the query `{namespace="devops"}` with `limit=20`
- **THEN** it raises `KubernetesLoggingError` whose text names a pod, a pod label, `loki.url`, `grafana.url` and `--loki-url`, and the process fake records no call

### Requirement: Filter reads the whole window
The fallback SHALL pass `--tail=-1` to `kubectl logs` when the query holds a `|=` filter.

#### Scenario: Filter query argv
- **WHEN** the query is `{namespace="devops", pod="api-0"} |= "Repository not found"` and the fallback runs kubectl
- **THEN** the recorded `kubectl logs` argv holds `--tail=-1` and holds no `--tail=20`

### Requirement: Limit stays without a filter
The fallback SHALL pass `--tail=<limit>` to `kubectl logs` when the query holds no `|=` filter.

#### Scenario: No-filter query argv
- **WHEN** the query is `{namespace="devops", pod="api-0"}` with `limit=20` and no `|=` filter
- **THEN** the recorded `kubectl logs` argv holds `--tail=20`

### Requirement: Newest matches kept
The fallback SHALL return the newest `limit` lines that match the `|=` filters when it reads more lines than `limit`.

#### Scenario: Match in the first line
- **WHEN** the process fake gives all 50 lines for `--tail=-1` and the last 20 lines for `--tail=20`, and the query is `{namespace="devops", pod="api-0"} |= "Repository not found"` with `limit=20`, and line 1 of 50 holds the text
- **THEN** the result holds that matching entry

### Requirement: CLI reports the kubectl failure
The `devops k8s logs` command SHALL exit with code 1 and print the kubectl stderr when the fallback raises `KubernetesLoggingError`.

#### Scenario: CLI exit code on a failed read
- **WHEN** a test runs `devops k8s logs --query '{namespace="devops", pod="api-0"}'` with the process fake answering the `kubectl logs` call with return code 1 and stderr `error: You must be logged in to the server`
- **THEN** the exit code is 1 and the output holds `error: You must be logged in to the server`

### Requirement: The Grafana proxy route of a log query

When `--loki-url` and `loki.url` are unset and `grafana.url` is set, `devops k8s logs` SHALL send `GET <grafana.url>/api/datasources/proxy/uid/<uid>/loki/api/v1/query_range` with the Grafana auth header, where `<uid>` is the uid of the one Loki datasource of that Grafana. It SHALL parse the answer as it parses a Loki answer and SHALL report the source `loki`.

#### Scenario: A query through the Grafana proxy
- **WHEN** `grafana.url` is `http://grafana.example.com:3000`, `loki.url` is unset, the Grafana holds one Loki datasource with uid `loki-1`, and `devops k8s logs '{app="web"}'` runs
- **THEN** the requests are `GET http://grafana.example.com:3000/api/datasources` and `GET http://grafana.example.com:3000/api/datasources/proxy/uid/loki-1/loki/api/v1/query_range`, the second carries `Authorization: Bearer <the Grafana token>`, and the result source is `loki`

#### Scenario: A Grafana with no Loki datasource
- **WHEN** `grafana.url` is set, `loki.url` is unset, and the Grafana holds no datasource of type `loki`
- **THEN** the command exits with status 1, prints a message that names `loki.url`, and sends no query request

#### Scenario: A Grafana with two Loki datasources
- **WHEN** `grafana.url` is set, `loki.url` is unset, and the Grafana holds two datasources of type `loki`
- **THEN** the command exits with status 1, prints a message that names `loki.url`, and sends no query request

### Requirement: The dry-run plan of the Grafana route

`devops k8s logs --dry-run` SHALL plan the route that a run takes and SHALL send no request, so a plan of the Grafana route makes no datasource lookup. The planned target SHALL be the Grafana base URL with `/api/datasources/proxy/uid/<uid>/loki/api/v1/<path>`, where `<uid>` stands for the uid that a run looks up and `<path>` is `query_range` for a log query and `query` for a metric query.

#### Scenario: The plan of a log query
- **WHEN** `grafana.url` is `http://grafana.example.com:3000`, `loki.url` is unset, and `devops k8s logs -q '{namespace="devops"}' --dry-run` runs
- **THEN** the command sends no request and prints one `GET` plan whose target starts with `http://grafana.example.com:3000/api/datasources/proxy/uid/` and ends with `/loki/api/v1/query_range`

#### Scenario: The plan of a metric query
- **WHEN** `grafana.url` is `http://grafana.example.com:3000`, `loki.url` is unset, and `devops k8s logs --metrics -q 'count_over_time({app="web"}[1h])' --dry-run` runs
- **THEN** the command sends no request and prints one `GET` plan whose target starts with `http://grafana.example.com:3000/api/datasources/proxy/uid/` and ends with `/loki/api/v1/query`

### Requirement: The help of --loki-url names the Grafana route

The help of the option `--loki-url` SHALL name the `loki.url` setting and the Grafana datasource proxy route, and the generated page `docs/commands/k8s.md` SHALL hold that help.

#### Scenario: The help text
- **WHEN** `devops k8s logs --help` runs
- **THEN** the help of `--loki-url` names `loki.url` and the Grafana proxy route

#### Scenario: The generated page
- **WHEN** `uv run devops docs generate` runs and then `uv run devops docs check` runs
- **THEN** the second command exits 0, and `docs/commands/k8s.md` holds the help of `--loki-url`

### Requirement: The Loki client reads a window in backward pages
`read_loki_window` of `src/devops_cli/k8s/logql.py` SHALL read a window of entries from `/loki/api/v1/query_range` in backward pages of `CONST_LOKI_PAGE_LIMIT` (5,000) entries. It SHALL send `start` and `end` as nanosecond Unix epochs and SHALL send no `since` parameter. After a full page it SHALL set the next `end` to the oldest timestamp of the page plus 1 ns and SHALL return each entry one time. It SHALL stop at a page shorter than the page size, or at a page that adds no entry.

#### Scenario: A full first page and a short second page
- **WHEN** the fake Loki answers a full first page and a short second page
- **THEN** the fake records two requests, the second `end` is the oldest timestamp of the first page plus 1 ns, and the read returns each entry one time

#### Scenario: An entry at the oldest timestamp of a page
- **WHEN** the second page holds one entry whose timestamp is the oldest timestamp of the first page
- **THEN** the read returns that entry

#### Scenario: A page that adds no entry
- **WHEN** the second page holds only entries that the read already returned
- **THEN** the read stops and sends no third request

#### Scenario: The page size of a request
- **WHEN** the read runs with the default page size
- **THEN** each request holds `limit` 5000 and `direction` `BACKWARD`

### Requirement: The kubectl reads of a pod reach its API server
Each kubectl child of `devops k8s logs` and of the runner of the `devops k8s` commands SHALL get `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` from the environment, so kubectl uses the ServiceAccount of a pod that has no kubeconfig. When the native read of one pod fails, the command SHALL run `kubectl logs`, which picks the default container and the namespace of the context.

#### Scenario: Each kubectl read gets the in-cluster address
- **WHEN** `uv run pytest -q tests/commands/k8s/test_k8s_logs_native.py -k in_cluster_address` sets both keys, makes the native read fail with 403, and runs `devops k8s logs` for one pod, with `--follow`, and for a LogQL query with no Loki
- **THEN** each `kubectl logs` child may take both keys from the environment.

#### Scenario: kubectl keeps its defaults
- **WHEN** `uv run pytest -q tests/commands/k8s/test_k8s_logs_native.py -k defaults_to_kubectl` makes the native read of pod `web-0` fail with 400
- **THEN** the command runs `kubectl logs web-0 --tail=50` with no `--container` and exits 0.

#### Scenario: The MCP tool names the cause
- **WHEN** after the release, an agent opens a session on `/planning/mcp` with curl through `kubectl -n devops port-forward svc/mcp-server 18001:8001` (an `initialize` request, the `Mcp-Session-Id` header of its answer, and a `notifications/initialized` request), and sends a JSON-RPC `tools/call` request for `k8s_logs` with that header and pod `no-such-pod`, one time with namespace `devops` and one time with namespace `kube-system`, and reads the `data:` line of each `text/event-stream` answer
- **THEN** the first text holds `NotFound`, the second holds `Forbidden`, and neither holds `localhost:8080`.
