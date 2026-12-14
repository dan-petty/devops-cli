# Spec Delta

## ADDED Requirements

### Requirement: The collection install runs with no git prompt

`install_collections` SHALL start `ansible-galaxy collection install` with `GIT_TERMINAL_PROMPT=0` in the environment of the tool, so git fails at once instead of waiting on a credential prompt. `install_requirements` SHALL take an optional environment that it merges over the environment of the repo's `ansible.cfg`, with `ANSIBLE_COLLECTIONS_PATH` of the target folder above it. `devops infra onboard` SHALL pass no environment, so the install of a person keeps its prompt.

#### Scenario: The environment of the install

- **WHEN** a test calls `install_collections` on a project whose requirements file holds one `type: git` requirement, and `ansible-galaxy` exits 0
- **THEN** the recorded environment of the `ansible-galaxy` call holds `GIT_TERMINAL_PROMPT=0`

#### Scenario: The onboard install passes no git key

- **WHEN** a test runs the roles row of `devops infra onboard` on a repository that pins a collection, with `ansible-galaxy` doubled to exit 0
- **THEN** the recorded environment of the `ansible-galaxy` call holds no `GIT_TERMINAL_PROMPT`

#### Scenario: The install of a person keeps its prompt

- **WHEN** a test calls `install_requirements` once with no environment and once with `GIT_TERMINAL_PROMPT=0` in the environment, and `ansible-galaxy` exits 0
- **THEN** the first recorded call holds no `GIT_TERMINAL_PROMPT`, the second holds `0`, and each call holds `ANSIBLE_COLLECTIONS_PATH` of the target folder

### Requirement: A failed install of a Git collection names the supported sources

A Git collection SHALL install only when its remote needs no credential. When the install fails or times out and the requirements file holds a Git requirement, `install_collections` SHALL raise `InfraReadError` whose message names the identifier of each Git requirement, ADR 0061, `type: galaxy`, `type: file`, `type: dir`, `type: subdirs` and `type: url`.

#### Scenario: A private Git remote fails

- **WHEN** a test calls `install_collections` on a project whose requirements file holds one `type: git` requirement named `community.private`, and `ansible-galaxy` exits 1 with `fatal: could not read Username`
- **THEN** the raised `InfraReadError` holds `community.private`, `ADR 0061`, `type: galaxy`, `type: file`, `type: dir`, `type: subdirs`, `type: url`, the exit code 1 and that last line

#### Scenario: A private Git remote times out

- **WHEN** a test calls `install_collections` on a project whose requirements file holds one `type: git` requirement named `community.private`, and the install raises `subprocess.TimeoutExpired` with 600 s
- **THEN** the raised `InfraReadError` holds `community.private`, `ADR 0061`, `type: galaxy`, `type: file`, `type: dir`, `type: subdirs`, `type: url` and `600`

### Requirement: A failed install with no Git collection keeps its error

`install_collections` SHALL raise an `InfraReadError` when the install fails or times out and the requirements file holds no Git requirement: the error of the failed install, or the timeout in seconds. It SHALL name no collection source.

#### Scenario: A Galaxy collection fails

- **WHEN** a test calls `install_collections` on a project whose requirements file holds only `type: galaxy` requirements, and `ansible-galaxy` exits 1 with `ERROR! Failed to resolve the requested dependencies`
- **THEN** the raised `InfraReadError` holds `ansible-galaxy collection install stopped with exit code 1` and that line, and holds no `ADR 0061`

#### Scenario: A Galaxy collection times out

- **WHEN** a test calls `install_collections` on a project whose requirements file holds only `type: galaxy` requirements, and the install raises `subprocess.TimeoutExpired` with 600 s
- **THEN** the raised `InfraReadError` holds `600` and holds no `ADR 0061`

### Requirement: A collection of a Git remote that installs is kept

`install_collections` SHALL return the folder of the install, keyed by the SHA-256 of the requirements file, when the install succeeds, also when the requirements file holds a `type: git` requirement.

#### Scenario: A public Git remote installs

- **WHEN** a test calls `install_collections` on a project whose requirements file holds one `type: git` requirement, and `ansible-galaxy` exits 0
- **THEN** the function returns the install folder of that version of the requirements file, and the tool records one `ansible-galaxy collection install` call

### Requirement: The requirements file gives the Git collections

`git_collection_names` SHALL return the identifier of each Git requirement of the top-level `collections:` list of a collection requirements file, as `ansible-galaxy` resolves it, and of no other requirement. It SHALL skip an entry that is neither a mapping nor a string, and give no name for a file that does not read as that mapping.

#### Scenario: What a Git requirement is

- **WHEN** the test reads the identifiers
- **THEN** a mapping with `type: git` gives its `name`, else its `source`; a mapping with no `type` gives its `name` when it starts with `git+` or `git@`; a plain string entry gives the string when it starts with `git+` or `git@`

#### Scenario: A mixed requirements file

- **WHEN** the test gives `git_collection_names` a file with one `type: galaxy`, one `type: git` and one `type: file` requirement
- **THEN** it returns only the name of the `type: git` requirement

#### Scenario: A Git requirement with no name

- **WHEN** a `type: git` requirement holds a `source` and no `name`
- **THEN** `git_collection_names` returns the `source` as its identifier

#### Scenario: A Git requirement with no type

- **WHEN** the requirements file holds a mapping with no `type` and the `name` `git+https://example.com/org/priv.git`, and a plain string entry `git+https://example.com/org/other.git,main`
- **THEN** `git_collection_names` returns both identifiers

#### Scenario: An entry that is no Git requirement

- **WHEN** the requirements file holds a mapping with no `type` and a `source` that starts with `git+`, a mapping with `type: galaxy` and a `git+` name, and an entry that is a number
- **THEN** `git_collection_names` returns no name and raises no error
