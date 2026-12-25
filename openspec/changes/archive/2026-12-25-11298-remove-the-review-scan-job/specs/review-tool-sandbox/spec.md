## REMOVED Requirements

### Requirement: A review runs its tools in the sandbox, or directly in the runner pod
**Reason**: No review gets the direct executor, and a review in a runner pod starts no scanner (ADR 0081, #11298).
**Migration**: The requirement "A review runs its tools in the sandbox or not at all" replaces it.

### Requirement: A review in the runner pod fails closed when a scanner is missing
**Reason**: A review in a runner pod starts no scanner, so it cannot miss one (ADR 0081, #11298).
**Migration**: The requirement "A review in a runner pod starts no scanner" says what such a review reports.

## ADDED Requirements

### Requirement: A review runs its tools in the sandbox or not at all
`devops review path`, `devops review branch`, `devops review pr` and their MCP tools SHALL run every analyzer, evidence tool and canary in `SandboxToolExecutor`, except in the pod of a runner Job, where they SHALL start none. An orchestrator, a mypy scan and a canary that get no executor SHALL use the sandbox. Each run SHALL record its executor, `sandbox` or `direct`. No option, config key or MCP parameter SHALL turn the sandbox off, and no review SHALL get `DirectToolExecutor`.

#### Scenario: A review that gets no executor
- **WHEN** an orchestrator that got no executor scans a Python file on a host that can start the sandbox
- **THEN** each command that starts a tool starts bubblewrap with the tool in it, and the record of each run names the executor `sandbox`

#### Scenario: A dry run
- **WHEN** a scan of Bandit, Gitleaks, Semgrep, Trivy, kube-linter, Pluto, osv-scanner, Ruff or mypy runs in a dry run
- **THEN** it starts no tool and gives its dry-run outcome

#### Scenario: The inputs of the choice
- **WHEN** a test reads the parameters of `review_tool_executor` and calls it for a runner pod and for another host
- **THEN** `in_runner` is the only parameter, the runner pod gets `RunnerPodRefusedToolExecutor`, and the other host gets `SandboxToolExecutor`

### Requirement: A review in a runner pod starts no scanner
A review in the pod of a runner Job SHALL start no analyzer, evidence tool or canary, and SHALL say that the scanners did not run, with the reason (ADR 0081).

#### Scenario: A review in the runner pod
- **WHEN** `devops review` runs on a sample diff with the setting `roadmap.implement.in_runner` true
- **THEN** the review starts no command of a scanner and no bubblewrap, reports no finding of a scanner, and prints that the scanners do not run in a runner pod
