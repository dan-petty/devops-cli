# Spec Delta

## ADDED Requirements

### Requirement: Dashboards get prints on stdout by default
`devops grafana dashboards get <uid>` SHALL print the dashboard JSON on stdout and write no file when `--output` is absent or is `-`, and SHALL write the file and print the `Exported` line when `--output` names a path in the current folder.

#### Scenario: No output option
- **WHEN** `uv run pytest tests/commands/test_grafana.py` runs `devops grafana dashboards get cluster-overview` in an empty folder against a fake Grafana
- **THEN** the command exits 0, stdout parses as JSON equal to the served document, and the folder holds no new file

#### Scenario: A dash
- **WHEN** the same command runs with `--output -`
- **THEN** the result is the same and no file named `-` exists

#### Scenario: A path
- **WHEN** the command runs with `--output exported.json`
- **THEN** the file holds the JSON
