# Spec Delta

## Purpose

The form of each tool that a role endpoint of the MCP server publishes to a client such as Open WebUI: only tools that give data in the pod of the server, a one-line description for a model, no option that only changes the form of the output or holds the call open, and a required repository.

## ADDED Requirements

### Requirement: A role tool publishes no option that only changes the output form or waits
A tool of a job role endpoint SHALL NOT publish `dry_run`, `json_fields`, `jq_expr`, `template`, `follow`, `watch`, `interval` or `color`. A call on a role endpoint that gives one of these options SHALL be refused before a command runs. The stdio server SHALL keep these options.

#### Scenario: The schemas of each job role
- **WHEN** A test lists the tools of the planning, implementation and review role servers.
- **THEN** No input schema holds one of the 8 options.

#### Scenario: A call with a left-out option
- **WHEN** A client calls `gh_issue_view` on the planning role server with `number`, `repo` and `dry_run`.
- **THEN** The result is an error that names `dry_run`, and no command reaches the dispatcher.

#### Scenario: The stdio server keeps the options
- **WHEN** A test reads `gh_issue_view` and `k8s_logs` of the stdio server.
- **THEN** `gh_issue_view` publishes `dry_run`, `json_fields`, `jq_expr` and `template` and an optional `repo`, and `k8s_logs` publishes `follow` and its LogQL options.

### Requirement: A job role holds no tool that the pod cannot serve
The tool registry SHALL NOT hold `k8s_audit`, `gh_project_list`, `k8s_tempo_info`, `telemetry_profile` or `telemetry_logfire`, so no job role holds them. The `k8s_logs` tool of a role endpoint SHALL NOT publish `query_arg`, `query`, `limit` or `since`, which only its LogQL mode reads.

#### Scenario: The planning role
- **WHEN** A test lists the tools of the planning role server.
- **THEN** The list holds none of the 5 tools, and the schema of `k8s_logs` holds `pod`, `container`, `namespace` and `tail` and none of the 4 LogQL options.

#### Scenario: The registry
- **WHEN** A test reads the names of `TOOLS`.
- **THEN** The names hold none of the 5 tools.

### Requirement: A role tool requires its repository
Each tool of a job role endpoint that publishes `repo` SHALL require it as a string of 1 to 200 characters, and its description SHALL say that the server has no default repository. A call with no `repo` SHALL be refused before a command runs.

#### Scenario: The schemas of each job role
- **WHEN** A test lists the tools of the planning, implementation and review role servers.
- **THEN** Each tool that publishes `repo` lists it as required, with the type `string` and a description that holds "no default repository".

#### Scenario: A call with no repository
- **WHEN** A client calls `gh_issue_view` on the planning role server with `number` only.
- **THEN** The result is an error that names `repo`, and no command reaches the dispatcher.

#### Scenario: A call with a repository
- **WHEN** A client calls `gh_issue_view` on the planning role server with `number` 7 and `repo` `octo/example`.
- **THEN** The dispatcher gets `gh issue view 7 --repo octo/example`.

### Requirement: A role tool describes itself with its registry purpose
The description of each tool of a job role endpoint SHALL be the purpose of its entry in `src/devops_cli/roadmap/tools.py`.

#### Scenario: The descriptions of each job role
- **WHEN** A test lists the tools of the planning, implementation and review role servers.
- **THEN** The description of each tool equals the purpose of its registry entry.
