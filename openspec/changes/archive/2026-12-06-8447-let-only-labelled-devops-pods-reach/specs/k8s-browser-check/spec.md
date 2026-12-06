# Spec Delta

## MODIFIED Requirements

### Requirement: A pod with no browser client label is refused
The command SHALL probe TCP 3000 of the browser Service from a pod that carries no `browser-client` label, and SHALL exit 1 when that connect succeeds. The message `browser_check_label_probe_failed` and the help of `devops k8s browser-check` SHALL say that the egress policies of namespace `devops` select the pods that reach the browser server.

#### Scenario: The unlabeled pod is refused
- **WHEN** the probe pod opens the connection
- **THEN** the command exits 1 when the connect opens, and the check passes only when no connection opens

#### Scenario: The failure message and the help name the egress policies
- **WHEN** the probe pod opens the connection, and a person runs `devops k8s browser-check --help`
- **THEN** the failure message and the help say that the egress policies of namespace `devops` select the pods that reach the browser server, which `tests/commands/k8s/test_k8s_browser_check.py` asserts offline
