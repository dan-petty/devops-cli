# devops-configmap-layering Specification

## Purpose

Layered `DEVOPS_CLI_CONFIG_OVERRIDE` settings precedence, checked-in `k8s/devops/` parameterized ConfigMaps (`devops-cli-config`, `devops-cli-config-sandbox`, `devops-cli-config-overrides`), projected `/config` volume mounts, and Argo CD GitOps lifecycle behavior.

## Requirements

### Requirement: Layered DEVOPS_CLI_CONFIG_OVERRIDE settings source
The settings loader SHALL read an optional YAML file named by `DEVOPS_CLI_CONFIG_OVERRIDE` with higher precedence than `DEVOPS_CLI_CONFIG`, project config, and global config, and lower precedence than `DEVOPS_CLI_*` environment variables, including cache invalidation and `devops config audit-keys`.

#### Scenario: Override file supersedes project config below env vars
- **WHEN** `DEVOPS_CLI_CONFIG_OVERRIDE` points to a YAML file setting `service.github_requests_per_hour` alongside a lower-layer `DEVOPS_CLI_CONFIG`
- **THEN** `load_settings()` returns the override value unless a `DEVOPS_CLI_*` environment variable overrides it

### Requirement: Checked-in parameterized k8s/devops ConfigMaps and projected mounts
`k8s/devops/` SHALL track `configmap.yaml`, credential-free `configmap-sandbox.yaml`, and empty `configmap-overrides.yaml`, and every `k8s/devops/` workload SHALL set `DEVOPS_CLI_CONFIG_OVERRIDE=/config/overrides.yaml` over a two-source projected `/config` volume validated by `ValidatingAdmissionPolicy roadmap-service-jobs`.

#### Scenario: Checked-in ConfigMaps and workload mounts pass k8s gate checks
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops`
- **THEN** all ConfigMaps validate against `Settings`, `devops-cli-config-sandbox` drops credential keys, and admission policy checks enforce both projected sources and `DEVOPS_CLI_CONFIG_OVERRIDE`

### Requirement: The devops ConfigMaps hold the Loki address
ConfigMap `devops-cli-config` and its credential-free copy `devops-cli-config-sandbox` of `k8s/devops/` SHALL set `loki.url` to `http://loki.logging.svc.cluster.local:3100`, beside `grafana.url`, so each Loki reader in a cluster Job reads the address from one place.

#### Scenario: The render of the devops stack holds the key
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the `devops-cli.yaml` of ConfigMap `devops-cli-config` and of ConfigMap `devops-cli-config-sandbox` each holds `loki.url` with the value `http://loki.logging.svc.cluster.local:3100`, beside `grafana.url`

#### Scenario: The base passes the manifest check
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the base that holds the key
- **THEN** the hook exits 0

### Requirement: The base ConfigMaps set an empty installation_ids map

`k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` SHALL set `service.github_app.installation_ids` to an empty map and SHALL hold no owner entry.

#### Scenario: The base ConfigMaps validate with no owner entry
- **WHEN** `uv run devops k8s lint k8s/devops` and `uv run pre-commit run kubeconform --hook-stage manual --all-files` validate the product base
- **THEN** both exit 0, and `git grep -n -F "owner: 1" -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` prints nothing

### Requirement: A cluster override adds its owner to the empty base map

The settings loader SHALL give a map with exactly the owner that the cluster override names when the base layer sets `service.github_app.installation_ids` to an empty map and the override file names one owner.

#### Scenario: One owner override over the empty base map
- **WHEN** `DEVOPS_CLI_CONFIG` names a file with `service.github_app.installation_ids: {}` and `DEVOPS_CLI_CONFIG_OVERRIDE` names a file with `{"example": 123456}`, and the settings load
- **THEN** `load_settings().service.github_app.installation_ids` is exactly `{"example": 123456}`

### Requirement: The cluster document states that the override sets the owner map

`docs/CLUSTER.md` SHALL state that the base ConfigMaps set `service.github_app.installation_ids` to an empty map and that the cluster override must set it, with an example in `example` form.

#### Scenario: The document names the setting and the example
- **WHEN** `git grep -n -F '{"example": 123456}' docs/CLUSTER.md` runs
- **THEN** it prints the line of the Go-live check and exits 0

#### Scenario: The Markdown of the changed document passes its lint
- **WHEN** `uv run pre-commit run rumdl-check --files docs/CLUSTER.md` runs
- **THEN** it exits 0

### Requirement: The base ConfigMaps set no App id
`k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` SHALL NOT set `service.github_app.app_id` or `service.github_app.installation_id`, and SHALL keep `service.github_app.installation_ids` as an empty map and `service.github_app.slug`.

#### Scenario: The App id placeholder leaves the base
- **WHEN** `git grep -n -E 'app_id: 1$|installation_id: 1$' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` runs
- **THEN** it prints no line and exits 1

#### Scenario: The slug and the empty owner map stay
- **WHEN** `git grep -n -F -e 'installation_ids: {}' -e 'slug: devops-cli-service' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` runs
- **THEN** it prints 4 lines, one of each key in each file, and exits 0

### Requirement: The Cluster overrides row states that the base holds no value
The `Cluster overrides` row of `k8s/README.md` SHALL state that the base holds no value for `service.repos`, `service.github_app.app_id` and `service.github_app.installation_ids`, and that a deploy with no override stops at the Service start check with an error that names the missing setting.

#### Scenario: The row names the settings and the stop
- **WHEN** `git grep -n -A 4 -F 'Cluster overrides' -- k8s/README.md` runs
- **THEN** the output names `service.repos`, `service.github_app.app_id`, `service.github_app.installation_ids` and the Service start check

#### Scenario: The changed Markdown passes its lint
- **WHEN** `uv run pre-commit run rumdl-check --files k8s/README.md` runs
- **THEN** it exits 0

### Requirement: The base ConfigMaps set the repository list to an empty list
`k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` SHALL set `service.repos` to an empty list and SHALL hold no `roadmap.resolve.repos` key, so one repository list serves the Service and the resolve row.

#### Scenario: The repository placeholder leaves the base
- **WHEN** `git grep -n -F -e 'owner/repo' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` runs
- **THEN** it prints no line and exits 1

#### Scenario: One list is empty in both files
- **WHEN** `git grep -n -F 'repos: []' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` runs
- **THEN** it prints 2 lines, one under `service` in each file, and exits 0

### Requirement: The override config layer cannot set a row mode
The settings load SHALL refuse a dotted key of a setting whose type is `RowMode` in the file that `DEVOPS_CLI_CONFIG_OVERRIDE` names. It SHALL raise `ConfigurationError` with `key` set to that dotted key and a message that names the file and the ADR 0048 rule. The project file, the global file and the product base ConfigMap SHALL keep their row modes.

#### Scenario: An override file sets a row mode
- **WHEN** `DEVOPS_CLI_CONFIG_OVERRIDE` names a file that sets `roadmap.brain.mode` to `on`, and the settings load
- **THEN** `load_settings()` raises `ConfigurationError` with `key` equal to `roadmap.brain.mode`, and the message names the override file and states that the merge of a person in the product base sets a row mode

#### Scenario: Each RowMode field is refused
- **WHEN** the override file sets the dotted key of any field of the settings whose type is `RowMode`
- **THEN** `load_settings()` raises `ConfigurationError` with `key` equal to that dotted key

#### Scenario: A project file keeps a row mode
- **WHEN** `DEVOPS_CLI_CONFIG` names a file that sets `roadmap.brain.mode` to `on`, no override file is set, and the settings load
- **THEN** `load_settings()` returns and `settings.roadmap.brain.mode` is `on`

#### Scenario: The override file keeps a key that is not a row mode
- **WHEN** the override file sets `roadmap.implement.repair_rounds` and `service.github_app.installation_ids`, and the settings load
- **THEN** `load_settings()` returns and both values are set

### Requirement: deploy-stack renders the credential-free sandbox ConfigMap
On a native cluster without Argo CD, `devops k8s deploy-stack --stack devops` SHALL render and apply ConfigMap `devops-cli-config-sandbox` from the active config after applying `k8s/devops/` manifests and `devops-cli-config`; on an Argo CD cluster, it SHALL skip imperative ConfigMap writes so Argo CD manages checked-in ConfigMaps via GitOps.

#### Scenario: Deploy the devops stack on a native cluster
- **WHEN** deploy-stack runs for the devops stack on a native cluster
- **THEN** the command applies checked-in manifests first and then sends `devops-cli-config` and `devops-cli-config-sandbox` on stdin

#### Scenario: Deploy the devops stack on an Argo CD-managed cluster
- **WHEN** deploy-stack runs for the devops stack on a cluster that Argo CD manages
- **THEN** the command skips imperative ConfigMap writes and lets Argo CD sync checked-in `devops-cli-config*`

### Requirement: The sandbox ConfigMap drops every credential key at any depth
The rendered `devops-cli-config-sandbox` SHALL omit every key of its `devops-cli.yaml` value whose lower-case name holds a word of `CONST_MCP_SECRET_PARAMETER_WORDS` and whose value is not a number or a boolean, at any depth of maps and lists, and SHALL keep every other key with its value.

#### Scenario: Credential keys at the top level and nested
- **WHEN** the template config holds github_token, api_key, db_password and a secret key beside non-credential keys
- **THEN** the rendered devops-cli.yaml value holds none of those four keys and still holds the non-credential keys with their values

### Requirement: The sandbox ConfigMap keeps a number under a credential-like name
The rendered `devops-cli-config-sandbox` MUST keep a key whose name holds a word of `CONST_MCP_SECRET_PARAMETER_WORDS` when its value is a number or a boolean, because a number or a boolean is no credential: each credential of the settings is text.

#### Scenario: Token budgets of a template
- **WHEN** the sandbox ConfigMap is rendered from a template that holds `roadmap.stage.limit` and `roadmap.review.token_budget` as numbers
- **THEN** the rendered devops-cli.yaml value holds the two keys with their template values

### Requirement: The sandbox ConfigMap keeps its name and its data key
The rendered ConfigMap MUST keep the name `devops-cli-config-sandbox` and the single data key `devops-cli.yaml`.

#### Scenario: Name and data key are stable
- **WHEN** the sandbox ConfigMap is rendered from any config
- **THEN** metadata.name is devops-cli-config-sandbox and data holds exactly the key devops-cli.yaml

### Requirement: teardown-stack deletes the sandbox ConfigMap
The command `devops k8s teardown-stack --stack devops` SHALL delete ConfigMap `devops-cli-config-sandbox` with `--ignore-not-found`, as it deletes `devops-cli-config`.

#### Scenario: Tear down the devops stack
- **WHEN** the teardown runs for the devops stack
- **THEN** the command issues kubectl delete configmap devops-cli-config-sandbox -n devops --ignore-not-found and exits 0 when the ConfigMap is absent

### Requirement: A dry run names the sandbox ConfigMap and prints no value of it
The commands `devops k8s deploy-stack --stack devops --dry-run` and `devops k8s teardown-stack --stack devops --dry-run` SHALL name the sandbox ConfigMap with the other rendered resources and SHALL print no value of it.

#### Scenario: Dry run of the devops stack
- **WHEN** the command runs with --dry-run for the devops stack
- **THEN** the details name devops/devops-cli-config-sandbox and hold none of its content

### Requirement: A test names each credential key of the rendered config
A test SHALL parse the rendered ConfigMap, walk every key of the `devops-cli.yaml` value at any depth, and name each key whose lower-case name holds a word of `CONST_MCP_SECRET_PARAMETER_WORDS` and whose value is not a number or a boolean.

#### Scenario: The walk names a credential key
- **WHEN** the walk runs on a hand-built config that holds github_token at the top level and ai.api_key nested
- **THEN** it names github_token and ai.api_key

#### Scenario: The rendered ConfigMap holds no credential key
- **WHEN** the walk runs on devops-cli-config-sandbox rendered from a template that holds a credential key at the top level and one nested
- **THEN** it names no key
