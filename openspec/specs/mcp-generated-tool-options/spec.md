# mcp-generated-tool-options Specification

## Purpose

Which long-running options a generated MCP tool publishes, and how a call that gives one of them is refused before a command starts.

## Requirements

### Requirement: No generated tool publishes watch or follow

Every generated MCP tool SHALL omit `watch` and `follow` from its published input schema.

#### Scenario: The stdio tool schemas omit the long-running options

- **WHEN** a test lists the tools of the stdio server with `published_schemas()`
- **THEN** the schema map names `argo_cd_applications_list`, `argo_cd_applications_get`, `review_path`, `k8s_logs` and `k8s_security_stream`, and no schema has a `watch` property or a `follow` property

### Requirement: No generated tool publishes an option that acts only with a denied option

A generated MCP tool SHALL omit `interval` from `argo_cd_applications_list` and `argo_cd_applications_get`, `debounce_ms` from `review_path`, and `duration` from `k8s_security_stream`, because each acts only with `watch` or `follow`.

#### Scenario: The stdio tool schemas omit the companion options

- **WHEN** a test lists the tools of the stdio server with `published_schemas()`
- **THEN** the schema of `argo_cd_applications_list` and `argo_cd_applications_get` has no `interval` property, the schema of `review_path` has no `debounce_ms` property, and the schema of `k8s_security_stream` has no `duration` property
- **AND** the schema of `pr_monitor` keeps `interval` and the schema of `k8s_chaos` keeps `duration`

### Requirement: A generated tool refuses a long-running option before dispatch

A generated tool SHALL refuse a call that gives `watch`, `follow` or an option of the requirement above, with `HALLUCINATED_PARAM`, before the MCP dispatcher runs a command.

#### Scenario: Argo CD applications list with watch

- **WHEN** a test calls the `argo_cd_applications_list` tool with `watch` set to true
- **THEN** the call fails with `HALLUCINATED_PARAM` and the test records no call on the MCP dispatcher

#### Scenario: K8s logs with follow

- **WHEN** a test calls the `k8s_logs` tool with `follow` set to true
- **THEN** the call fails with `HALLUCINATED_PARAM` and the test records no call on the MCP dispatcher

#### Scenario: K8s security stream with duration

- **WHEN** a test calls the `k8s_security_stream` tool with `duration` set to 5
- **THEN** the call fails with `HALLUCINATED_PARAM` and the test records no call on the MCP dispatcher
