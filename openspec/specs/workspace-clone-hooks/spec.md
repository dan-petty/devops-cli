# workspace-clone-hooks Specification

## Purpose

How `devops devcontainer post-start` installs the git hooks of the clones in a workspace, and which clones it leaves unchanged.

## Requirements

### Requirement: A start installs the git hooks of each own clone
A clone under `repos.base_dir` is own when its origin is in `github.default_org` or is a repository of `pr.merge.agent_repositories`. `devops devcontainer post-start` SHALL install the hooks of each own clone with a `.pre-commit-config.yaml` that lacks a hook of a type in its `default_install_hook_types`. It SHALL start no program for a clone that has each hook or has no `.pre-commit-config.yaml`.

#### Scenario: An own clone with three hook types
- **WHEN** a test runs the start with a clone of `github.default_org` that names `pre-commit`, `commit-msg` and `pre-push`
- **THEN** the clone has a hook of each type
- **AND** a second start installs nothing

#### Scenario: A clone with no configuration
- **WHEN** an own clone has no `.pre-commit-config.yaml`
- **THEN** the start leaves it unchanged

### Requirement: A clone of another owner gets no hook
`devops devcontainer post-start` SHALL install no hook in a clone that is not own. The output SHALL name each such clone that has a `.pre-commit-config.yaml` as skipped.

#### Scenario: A clone of another owner
- **WHEN** a test runs the start with a clone of `someone/tool` that has a `.pre-commit-config.yaml`
- **THEN** the clone has no hook, and the output names `someone/tool` as skipped

### Requirement: A failure in one clone does not stop the next
When the hooks of a clone cannot be installed, `devops devcontainer post-start` SHALL print a warning with the name of the clone, go on with the next clone and keep its exit code.

#### Scenario: Two clones and a failure in the first
- **WHEN** the installation in the first of two own clones exits 1, does not end in time or does not start
- **THEN** the output names the first clone in a warning, and the second clone has its hooks
