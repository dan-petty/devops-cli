## ADDED Requirements

### Requirement: The kube-linter table renders at the width of its console
The kube-linter table SHALL render at the width of the `rich.console.Console` that prints it, and SHALL take no width and no colour mode from the shell. A console of width 300 SHALL print the whole title of a finding on one line, also when the environment sets `FORCE_COLOR=1` and `GITHUB_ACTIONS=true`.

#### Scenario: A forced terminal does not narrow the table
- **WHEN** a test renders `format_k8s_lint_table` for the finding title `[no-anti-affinity] object has 2 replicas but does not specify inter pod anti-affinity` through `Console(file=buf, color_system=None, width=300, force_terminal=False)` while `FORCE_COLOR=1` and `GITHUB_ACTIONS=true` are set
- **THEN** the table text holds `[no-anti-affinity] object has 2 replicas` on one line and equals the stored snapshot
