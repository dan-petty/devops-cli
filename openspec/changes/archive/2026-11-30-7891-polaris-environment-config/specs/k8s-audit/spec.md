## ADDED Requirements

### Requirement: An audit reads the Polaris config of the environment repository
`devops k8s audit` SHALL find the environment tree from `--k8s-dir`, else from the project profiles, as `devops k8s lint` does. When the repository that holds the tree has `.polaris.yaml`, the command SHALL run Polaris with `--config <file> --merge-config`, bind the file read-only in the sandbox, and name the file. With no environment tree or no such file, the command SHALL run Polaris with no `--config`.

#### Scenario: A repository with a config file
- **WHEN** the repository of the environment tree holds `.polaris.yaml` and `devops k8s audit` runs
- **THEN** Polaris runs with `--config` of that file and `--merge-config`, the sandbox binds the file read-only, and the command names it

#### Scenario: No config file or no environment tree
- **WHEN** the repository of the tree holds no `.polaris.yaml`, or no source gives an environment tree
- **THEN** Polaris runs with no `--config`

#### Scenario: A dry run
- **WHEN** `devops k8s audit --dry-run` runs for a repository with a config file
- **THEN** the planned command names the file and `--merge-config`
