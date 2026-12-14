# Spec Delta

## Purpose

Which long-running options a generated MCP tool publishes, and how a call that gives one of them is refused before a command starts.

## ADDED Requirements

### Requirement: No generated tool publishes watch or follow

Every generated MCP tool SHALL omit `watch` and `follow` from its published input schema.

#### Scenario: The stdio tool schemas omit the long-running options

- **WHEN** a test lists the tools of the stdio server with `published_schemas()`
- **THEN** the schema map names `argo_cd_applications_list`, `argo_cd_applications_get`, `review_path`, `k8s_logs` and `k8s_security_stream`, and no schema has a `watch` property or a `follow` property

### Requirement: A generated tool refuses a long-running option before dispatch

A generated tool SHALL refuse a call that gives `watch` or `follow`, with `HALLUCINATED_PARAM`, before the MCP dispatcher runs a command.

#### Scenario: Argo CD applications list with watch

- **WHEN** a test calls the `argo_cd_applications_list` tool with `watch` set to true
- **THEN** the call fails with `HALLUCINATED_PARAM` and the test records no call on the MCP dispatcher

#### Scenario: K8s logs with follow

- **WHEN** a test calls the `k8s_logs` tool with `follow` set to true
- **THEN** the call fails with `HALLUCINATED_PARAM` and the test records no call on the MCP dispatcher
