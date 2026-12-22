# project-profile Specification

## Purpose
How devops-cli resolves the project profile of a repository: its type and the facts of its files, from the type template, detection and the project file `.devops/project.toml`, each value with its source.

## Requirements

### Requirement: Layers merge from defaults to the project file
`resolve_profile` SHALL merge, from low to high precedence, the field defaults of `ProjectProfile`, the packaged type template `templates/profiles/<type>.toml`, the facts that detection reads, and `.devops/project.toml`. A table SHALL merge by key, and a scalar or a list SHALL replace the lower value. Each value that a layer gives SHALL record that layer as its source.

#### Scenario: Detection with no project file
- **WHEN** a repository has `ansible.cfg` with an inventory and `roles_path`, a folder `ansible/playbooks` and a folder `k8s`, and no `.devops/project.toml`
- **THEN** the type is `ansible-k8s` from `detected: ansible.cfg`, the inventory and the role folders come from `ansible.cfg`, the playbook folder is `ansible/playbooks`, the Kubernetes folder is `k8s`, and the offline group `offline` comes from `template: ansible-k8s`

#### Scenario: The project file wins
- **WHEN** `.devops/project.toml` sets `[ansible] offline_group = "retired"`
- **THEN** the offline group is `retired` with the source `.devops/project.toml`, and the other values keep their sources

### Requirement: Detection keeps paths in the repository
Detection SHALL read the inventory and `roles_path` of `ansible.cfg` relative to the file, and SHALL keep only paths in the repository. It SHALL leave out a role folder that does not exist.

#### Scenario: A roles path outside the repository
- **WHEN** `roles_path` is `ansible/roles:./roles:../roles` and only `ansible/roles` exists
- **THEN** the role folders are `ansible/roles`

### Requirement: The values to declare
The resolved profile SHALL give each value that differs from the type template, so that a project file can declare it.

#### Scenario: A detected profile
- **WHEN** the profile of a repository with no project file is resolved
- **THEN** the values to declare are the type, the inventory, the playbook folder, the role folders and the Kubernetes folder, and not the offline group of the template

### Requirement: An invalid project file is refused
`resolve_profile` SHALL raise `ConfigurationError` with the key `.devops/project.toml` when the file is not TOML, names an unknown type or holds an unknown key.

#### Scenario: An unknown type
- **WHEN** `.devops/project.toml` sets `extends = "cobol"`
- **THEN** `ConfigurationError` names `.devops/project.toml`

### Requirement: The profile names the package systems of the repository
The project profile SHALL hold the package system of each manifest at the root of the repository: PYPI for `pyproject.toml`, CARGO for `Cargo.toml`, NPM for `package.json` and GO for `go.mod`. A repository with none of these manifests SHALL hold no package system.

#### Scenario: A Rust repository
- **WHEN** `resolve_profile` resolves a repository that holds a `Cargo.toml`
- **THEN** its package systems hold CARGO and no PYPI

#### Scenario: A repository with no manifest
- **WHEN** `resolve_profile` resolves a repository with none of the four manifests
- **THEN** its package systems are empty

### Requirement: The profile names the root documents that the docs site does not publish

The project profile SHALL hold the list `docs.unpublished` of file names, empty when no layer gives it. `resolve_profile` SHALL refuse a value that is not a list of text with `ConfigurationError`. The docs site build, not the profile, checks that each name is a root document of the site.

#### Scenario: The project file names two documents

- **WHEN** `.devops/project.toml` sets `[docs] unpublished = ["AGENTS.md", "CHANGELOG.md"]`
- **THEN** the profile holds the two names with the source `.devops/project.toml`, and they are values to declare

#### Scenario: A value that is not a list

- **WHEN** `.devops/project.toml` sets `[docs] unpublished = "AGENTS.md"`
- **THEN** `ConfigurationError` names `.devops/project.toml`

### Requirement: An ansible.cfg that the parser refuses names the file
When the repository has an `ansible.cfg` that `configparser` cannot parse, `resolve_profile` SHALL raise `ConfigurationError` with the key `ansible.cfg`. The message SHALL name `ansible.cfg` and the message of the parser error.

#### Scenario: An ansible.cfg with no section header
- **WHEN** a repository has no `.devops/project.toml`, and its `ansible.cfg` holds the line `inventory = hosts` with no section header
- **THEN** a test of `resolve_profile` catches `ConfigurationError` with error code `CONFIGURATION_ERROR`, key `ansible.cfg`, and a message that names `ansible.cfg` and holds `File contains no section headers`

#### Scenario: A project file beside an ansible.cfg that the parser refuses
- **WHEN** `.devops/project.toml` holds a valid profile and `ansible.cfg` has no section header
- **THEN** `resolve_profile` raises the same `ConfigurationError` with the key `ansible.cfg`

### Requirement: A model error of the profile names each failed key
When the merged profile does not fit the profile model, `resolve_profile` SHALL raise `ConfigurationError` with the key `.devops/project.toml` whose message names each failed key, as the dotted location that Pydantic gives, and the Pydantic reason of that key.

#### Scenario: A value of the wrong type
- **WHEN** `.devops/project.toml` sets `[docs]` and `unpublished = "AGENTS.md"`, and every other value fits the profile model
- **THEN** a test of `resolve_profile` catches `ConfigurationError` whose message names `.devops/project.toml`, the key `docs.unpublished` and the reason `Input should be a valid list`

#### Scenario: Two failed keys
- **WHEN** `.devops/project.toml` sets `[ansible]` with `hosts = 3` and `[docs]` with `unpublished = "AGENTS.md"`
- **THEN** `ConfigurationError` names `.devops/project.toml`, the key `ansible.hosts` with the reason `Extra inputs are not permitted`, and the key `docs.unpublished` with the reason `Input should be a valid list`
