## ADDED Requirements

### Requirement: A manifest names only options of its command
A `devops` command line in a manifest of `k8s/devops/` SHALL name only long options that the command has.

#### Scenario: A manifest names an unknown option
- **WHEN** a manifest passes an option that the command does not have
- **THEN** the test `tests/k8s/test_manifest_cli_options.py` fails
