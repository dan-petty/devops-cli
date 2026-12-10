## MODIFIED Requirements

### Requirement: A span starts without VCS attributes when the working directory is gone
The telemetry client SHALL start a span, with no `vcs.*` attribute and no exception, when the working directory of the process no longer exists. When the working directory exists and lies inside a git repository, the Resource of the span SHALL hold the branch of that repository in `vcs.ref.name` and the revision in `vcs.revision_id`, and the tracer SHALL add no `vcs.ref.name` or `vcs.revision_id` to the span.

#### Scenario: The working directory was removed
- **WHEN** the working directory of the process is removed and a client starts a span
- **THEN** the span starts, and neither the span nor its Resource holds a `vcs.*` attribute

#### Scenario: The working directory is inside a git repository
- **WHEN** the working directory holds a `.git` directory whose `HEAD` names a branch and whose branch file holds a revision, and a client starts a span
- **THEN** the Resource holds that branch in `vcs.ref.name` and that revision in `vcs.revision_id`, and the tracer adds no `vcs.ref.name` or `vcs.revision_id` to the span

## ADDED Requirements

### Requirement: A span holds no Resource value
A span of `trace_span` SHALL hold no attribute that the Resource holds with the same value, such as `process.pid`, `k8s.cluster.name`, `vcs.ref.name` and `vcs.revision_id`.

#### Scenario: A span starts in a pod with Resource values
- **WHEN** `K8S_CONTEXT` and `POD_NAMESPACE` are set, the working directory is inside a git repository, and `trace_span` exports one span to the `FakeCollector`
- **THEN** no span attribute has the key and the value of a Resource attribute
- **AND** the span holds no `vcs.branch`, `vcs.commit`, `k8s.context` or `k8s.namespace`, and holds `k8s.namespace.name` with the value of `POD_NAMESPACE`

### Requirement: A span holds one name for each value
A span SHALL hold each value under its OpenTelemetry semantic convention name only. The tracer SHALL move a legacy name in the attributes that a span starts with, such as `vcs.branch`, `git.branch`, `k8s.context` or `k8s.namespace`, to that name, and SHALL keep a value that the caller gives under that name.

#### Scenario: A caller gives legacy names
- **WHEN** a span starts with the attributes `git.branch`, `k8s.pod` and `argo.app`
- **THEN** the exported span holds the values in `vcs.ref.name`, `k8s.pod.name` and `argo.application.name`, and holds no legacy name

### Requirement: Code gives the semantic convention name to a span that started
A caller of `SpanHandle.set_attribute` or `SpanHandle.set_attributes` SHALL give the semantic convention name, because the tracer cannot remove a name from a span that started. The one exception is `cli.error`, which holds the message of `error.message` again on the span of a failed command, as #9281 asks. #9324 removes it.

#### Scenario: The span of a request to the REST app
- **WHEN** the app of `create_app` in `devops_cli.server.app` answers `GET /health` and its span goes to the `FakeCollector`
- **THEN** the span `HTTP GET /health` holds `http.response.status_code` 200 and no `http.status_code`
