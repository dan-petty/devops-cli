## ADDED Requirements

### Requirement: Job-mode unexpected errors print a masked traceback to stderr
When an unexpected exception escapes a command in a cluster pod (`runs_in_cluster()` is true via `KUBERNETES_SERVICE_HOST`), the CLI SHALL write its masked traceback to stderr after the `UNEXPECTED_ERROR` line. The CLI SHALL NOT print a traceback on a workstation, for a `DevOpsCLIError`, or for a declined prompt (`None`).

#### Scenario: Unexpected error in a cluster pod
- **WHEN** `KUBERNETES_SERVICE_HOST` is set and a command raises an unhandled `RuntimeError`
- **THEN** the CLI exits with status 1 and writes `UNEXPECTED_ERROR` followed by `Traceback (most recent call last):` and the failing frame to stderr, with no traceback on stdout

#### Scenario: Workstation, reported error, and declined prompt omit tracebacks
- **WHEN** `KUBERNETES_SERVICE_HOST` is unset, or `_print_unexpected_traceback` receives a `DevOpsCLIError` or `None`
- **THEN** stderr holds no `Traceback (most recent call last):` line
