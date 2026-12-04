## ADDED Requirements

### Requirement: Runs without a checkout
The `devops ci freshness` command MUST run in a folder outside any git work tree, because it reads only the report file.

#### Scenario: Report read in a home folder
- **WHEN** The command runs with `--report` naming a valid Renovate report, and the current directory is outside any git work tree.
- **THEN** The command exits 0, prints no message about a git work tree, and the test OTLP sink receives the `devops_cli_dependencies_tracked` gauge of the report.
