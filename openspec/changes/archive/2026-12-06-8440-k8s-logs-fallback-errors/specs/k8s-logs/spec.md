## MODIFIED Requirements

### Requirement: Configured Loki URL resolution without a localhost default
`resolve_loki_url` SHALL return the explicit `loki_url` argument when set, else `loki.url`, and SHALL raise `KubernetesLoggingError` naming `loki.url` when neither is set. `DEFAULT_LOKI_URL` SHALL NOT be defined, and `execute_loki_query` SHALL declare `loki_url` without a default value. When no URL is set, `execute_logql_query` SHALL use `execute_kubectl_logql` without making HTTP requests.

#### Scenario: Kubectl fallback without a Loki URL
- **WHEN** `execute_logql_query` runs with `{app="web", namespace="devops"}` and no `loki.url` setting
- **THEN** the result has source `k8s_fallback` and no HTTP request is sent

## ADDED Requirements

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
- **THEN** it raises `KubernetesLoggingError` whose text names a pod, a pod label, `loki.url` and `--loki-url`, and the process fake records no call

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
