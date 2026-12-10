## ADDED Requirements

### Requirement: Deleted roadmap plan commands print a by-design hint
`src/devops_cli/core/usage_hints.yaml` SHALL hold a `by_design` row on `command_path: roadmap` for each of `typed: plan-check`, `typed: plan-recheck` and `typed: check-plan`. Each row SHALL say that the command was removed (#8364) and that a plan passes when `devops openspec validate <change> --strict` passes.

#### Scenario: Each deleted roadmap plan command prints its hint
- **WHEN** a test runs `devops roadmap plan-check` *(example)*, `devops roadmap plan-recheck` *(example)* and `devops roadmap check-plan` *(example)*
- **THEN** each run exits 2 and prints the hint that names `devops openspec validate <change> --strict`

### Requirement: Prometheus output flags print an other-name hint
`src/devops_cli/core/usage_hints.yaml` SHALL hold an `other_name` row on `command_path: prometheus query` and on `command_path: prometheus query-range` for each of `typed: -o` and `typed: --output`. Each row SHALL name `-f json` or `--json`.

#### Scenario: Each Prometheus output flag prints its hint
- **WHEN** a test runs `devops prometheus query up -o json` *(example)* and `devops prometheus query-range up --output json` *(example)*
- **THEN** each run exits 2 and prints the hint that names `-f json` or `--json`
