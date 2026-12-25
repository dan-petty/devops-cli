## ADDED Requirements

### Requirement: The ast-grep hook runs its files in one invocation
The hook `ast-grep-scan` of `.pre-commit-config.yaml` SHALL set `require_serial: true` and SHALL keep the `timeout` guard of its entry, so pre-commit starts the tool once over the files of the hook instead of once for each batch of them.

#### Scenario: The hook passes over all files
- **WHEN** a person runs `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual`
- **THEN** the command exits 0 and its log holds no `exit code: 124`

### Requirement: The kubeconform hook keeps its schemas
The hook `kubeconform` of `.pre-commit-config.yaml` SHALL keep each downloaded schema in a cache folder and SHALL ask only the location that holds the schema of a group. The job `Static Analysis` SHALL restore this folder between its runs. A resource with no schema SHALL fail the hook.

#### Scenario: The schema host does not answer
- **WHEN** the cache folder holds the schema of each kind of `k8s/devops`, and a person runs `HTTPS_PROXY=http://127.0.0.1:1 NO_PROXY=github.com uv run pre-commit run kubeconform --all-files --hook-stage manual`
- **THEN** the hook passes

#### Scenario: An empty cache and no schema host
- **WHEN** the same command runs with `XDG_CACHE_HOME` set to an empty folder
- **THEN** the hook fails and names each schema that it could not download

#### Scenario: A wrong field
- **WHEN** a manifest of `k8s/devops` holds a field that its schema does not name
- **THEN** the hook fails and names the resource and the field
