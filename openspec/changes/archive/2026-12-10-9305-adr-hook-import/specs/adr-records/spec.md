# adr-records Specification (delta)

## ADDED Requirements

### Requirement: The path history hook loads only what it needs
The module `devops_cli.docs.adr_path_history` SHALL NOT load `devops_cli.docs.generator` or `devops_cli.main` when Python imports it, SHALL NOT load `devops_cli.docs.path_collector`, `devops_cli.config.settings` or `devops_cli.roadmap.adr` at that import, and SHALL NOT load the path collector or the ADR reader when the change deletes no path, so that the hook ends inside its limit of 10 s on a busy host.

#### Scenario: Import the hook module in a fresh interpreter
- **WHEN** a test imports `devops_cli.docs.adr_path_history` in a fresh interpreter and lists the loaded modules
- **THEN** none of `devops_cli.docs.generator`, `devops_cli.main`, `devops_cli.docs.path_collector`, `devops_cli.config.settings` and `devops_cli.roadmap.adr` is loaded

#### Scenario: A commit deletes no path
- **WHEN** a test runs `adr_path_history_problems` on a repository with a staged edit and no deletion, in a fresh interpreter
- **THEN** it returns an empty list, and neither `devops_cli.docs.path_collector` nor `devops_cli.roadmap.adr` is loaded

#### Scenario: The docs package keeps its names
- **WHEN** a test reads each name of `devops_cli.docs.__all__` from the package
- **THEN** each equals the same name of `devops_cli.docs.generator`, and an unknown name raises `AttributeError`
