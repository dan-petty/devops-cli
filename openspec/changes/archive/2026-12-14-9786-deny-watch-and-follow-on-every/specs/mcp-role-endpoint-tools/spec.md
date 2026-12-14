# Spec Delta

## MODIFIED Requirements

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
