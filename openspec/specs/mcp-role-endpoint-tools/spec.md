# mcp-role-endpoint-tools Specification

## Purpose

The form of each tool that a role endpoint of the MCP server publishes to a client such as Open WebUI: only tools that give data in the pod of the server, a one-line description for a model, no option that gives a chat client no data, and a required repository.

## Requirements

### Requirement: A role tool publishes no option that gives a chat client no data

A tool of a job role endpoint SHALL NOT publish `dry_run`, `json_fields`, `jq_expr`, `template`, `color`, `json_output`, `follow`, `watch` or `interval`. A call on a role endpoint that gives one of these options SHALL be refused before a command runs. The stdio server SHALL keep these options, except `follow` and `watch`, which no generated tool publishes.

#### Scenario: The schemas of each job role

- **WHEN** A test lists the tools of the planning, implementation and review role servers.
- **THEN** No input schema holds one of the 9 options.

#### Scenario: A call with a left-out option

- **WHEN** A client calls `gh_issue_view` on the planning role server with `number`, `repo` and `dry_run`.
- **THEN** The result is an error that names `dry_run`, and no command reaches the dispatcher.

#### Scenario: The stdio server keeps the options

- **WHEN** A test reads `gh_issue_view`, `brain_search` and `k8s_logs` of the stdio server.
- **THEN** `gh_issue_view` publishes `dry_run`, `json_fields`, `jq_expr` and `template` and an optional `repo`, `brain_search` publishes `json_output`, and `k8s_logs` publishes its LogQL options and an optional `pod`, and neither `follow` nor `watch`.

### Requirement: A job role holds no tool that the pod cannot serve
No job role SHALL hold `k8s_audit`, `gh_project_list`, `k8s_tempo_info`, `telemetry_profile` or `telemetry_logfire`.

#### Scenario: The planning role
- **WHEN** A test lists the tools of the planning role server.
- **THEN** The list holds none of the 5 tools.

### Requirement: The k8s_logs tool of a role endpoint reads one named pod
The `k8s_logs` tool of a role endpoint SHALL NOT publish `query_arg`, `query`, `limit` or `since`, which only its LogQL mode reads. It SHALL require `pod` as an RFC 1123 subdomain of at most 253 characters, so a LogQL selector cannot select the LogQL mode. A call with no `pod`, or with a `pod` that is not such a name, SHALL be refused before a command runs.

#### Scenario: The schema of the tool
- **WHEN** A test lists the tools of the planning role server.
- **THEN** The schema of `k8s_logs` holds `pod`, `container`, `namespace` and `tail` and none of the 4 LogQL options.

#### Scenario: A LogQL selector or no pod
- **WHEN** A client calls `k8s_logs` on the planning role server with `pod` set to `{namespace="kube-system"}`, with no argument, with `namespace` only, or with `pod` set to `Web-0`.
- **THEN** The result is an error that names `pod`, and no command reaches the dispatcher.

#### Scenario: A pod name
- **WHEN** A client calls `k8s_logs` on the planning role server with `pod` `web-0` and `namespace` `devops`.
- **THEN** The dispatcher gets `k8s logs web-0 --namespace devops`, with the default options after them.

### Requirement: A role tool requires its repository
Each tool of a job role endpoint that publishes `repo` SHALL require it as an owner/name string of at most 200 characters, with no host and no dot in the owner, and its description SHALL say that the server has no default repository. A call with no `repo`, or with a `repo` that is not owner/name, SHALL be refused before a command runs.

#### Scenario: The schemas of each job role
- **WHEN** A test lists the tools of the planning, implementation and review role servers.
- **THEN** Each tool that publishes `repo` lists it as required, with the type `string` and a description that holds "no default repository".

#### Scenario: A call with no repository
- **WHEN** A client calls `gh_issue_view` on the planning role server with `number` only.
- **THEN** The result is an error that names `repo`, and no command reaches the dispatcher.

#### Scenario: A repository that is not owner/name
- **WHEN** A client calls `gh_issue_view` on the planning role server with `repo` set to `--web`, `https://github.com/octo/example`, `octo` or `octo.example/name`.
- **THEN** The result is an error that names `repo`, and no command reaches the dispatcher.

#### Scenario: A call with a repository
- **WHEN** A client calls `gh_issue_view` on the planning role server with `number` 7 and `repo` `octo/example`.
- **THEN** The dispatcher gets `gh issue view 7 --repo octo/example`.

### Requirement: A role tool describes itself with its registry purpose
The description of each tool of a job role endpoint SHALL be the purpose of its entry in `src/devops_cli/roadmap/tools.py`.

#### Scenario: The descriptions of each job role
- **WHEN** A test lists the tools of the planning, implementation and review role servers.
- **THEN** The description of each tool equals the purpose of its registry entry.

### Requirement: The planning tool list costs a third less than the stdio form of its tools
The descriptions and the compact input schemas of the planning role server SHALL cost at most two thirds of the characters of the stdio form of the tools that `/planning/mcp` served before #9767: the tools of the planning table and the 5 tools that the pod cannot serve.

#### Scenario: The cost of the planning list
- **WHEN** A test measures the listed planning tools and the stdio form of those 32 tools.
- **THEN** Three times the first cost is at most two times the second cost.

### Requirement: The planning role gives one pull request and a Grafana search
The planning role server SHALL give the read-only tools `pr_view` and `grafana_search`. `pr_view` SHALL run `devops pr view <number> --repo <owner/name>`, which shows the title, the state and the body of one pull request. `grafana_search` SHALL run `devops grafana search`, which searches the Grafana dashboards and folders by name.

#### Scenario: A planning call of pr_view
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_roles.py -k chat_read` calls `pr_view` on the planning role with `number` 7 and `repo` `octo/example`, and the fake dispatcher answers with a title and a body.
- **THEN** The reply holds the answer, and the command is `pr view 7 --repo octo/example`.

#### Scenario: A planning call of grafana_search
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_roles.py -k chat_read` calls `grafana_search` on the planning role with `query` `api`.
- **THEN** The reply holds the answer, and the command is `grafana search --query api`.

### Requirement: The planning role gives active firing Prometheus alerts

The planning role server SHALL give the read-only tool `prometheus_alerts_list`. `prometheus_alerts_list` SHALL run `devops prometheus alerts list`, which queries Prometheus `/api/v1/alerts` and defaults to `--state firing` so chat clients receive only firing alerts unless another state is requested.

#### Scenario: A planning call of prometheus_alerts_list returns firing alerts
- **WHEN** a client calls `prometheus_alerts_list` on the planning role endpoint with no arguments
- **THEN** the tool dispatches `prometheus alerts list` with `--state firing` and returns the firing alerts

#### Scenario: Command defaults to firing alerts and filters out pending alerts
- **WHEN** Prometheus `/api/v1/alerts` returns both a `firing` alert and a `pending` alert and `devops prometheus alerts list` runs with default options
- **THEN** the output includes the firing alert and omits the pending alert

### Requirement: Namespace events command and planning MCP tool
`devops k8s events --namespace <name>` SHALL list Kubernetes events for one namespace via `CoreV1Api.list_namespaced_event` and exit 0. `CONST_MCP_EXPOSURE_TABLE` SHALL expose `("k8s", "events")` with `read_only=True`, and `TOOLS` SHALL register `k8s_events` with the planning holder.

#### Scenario: Command lists events for one namespace only
- **WHEN** `devops k8s events --namespace devops` runs against a Kubernetes API double holding two events in `devops` and one in `other`
- **THEN** the command prints both `devops` events, omits the `other` namespace event, and exits 0

#### Scenario: Planning-role call dispatches k8s events with namespace
- **WHEN** the planning MCP role calls `k8s_events` with `{"namespace": "devops"}`
- **THEN** the dispatcher records one `("k8s", "events", "--namespace", "devops")` sub-command
