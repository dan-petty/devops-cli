# k8s-service-catalog Specification

## Purpose

Define the `devops k8s catalog` command that builds, checks, and formats the Markdown and JSON Kubernetes service catalog from rendered Argo CD Applications, `catalog.toml`, Sloth SLO specifications, Grafana service dashboards, and UI ingress annotations.

## Requirements

### Requirement: Shared Application renderer
The catalog command SHALL render each Argo CD Application of the environment tree with the shared `application_renders` renderer.

#### Scenario: Fixture environment tree
- **WHEN** the test runs `devops k8s catalog --k8s-dir <fixture>` with one kustomize Application and one chart Application whose `helm template` output is recorded
- **THEN** the command exits 0 and writes `<fixture>/CATALOG.md` with the Services, SLOs, Workloads by Application, Stores and Cluster classes sections

### Requirement: Workload glob patterns
The catalog command SHALL match each `workloads` value as an exact workload name or an `fnmatch` pattern.

#### Scenario: Glob pattern
- **WHEN** the fixture entry has `workloads = ["ollama-*"]` and the render holds `ollama-48gib` and `ollama-64gib`
- **THEN** both workloads belong to the entry and the command exits 0

### Requirement: Operator objects are workloads
The catalog command SHALL count a CloudNativePG `Cluster` and a Mattermost resource as workloads of their catalog entry.

#### Scenario: Operator object
- **WHEN** the fixture render holds a CloudNativePG `Cluster` named `llm-gateway-db` and a Mattermost resource named `mattermost`, and entries claim them
- **THEN** the command exits 0 and the two objects appear under their entries, not as unclaimed workloads

### Requirement: UI object matched by backend Service
The catalog command SHALL assign a UI object to a service by the namespace and the workloads that its backend Service selects.

#### Scenario: UI in ingress Application
- **WHEN** the fixture render holds an Ingress in Application `ingress` whose backend Service selects workload `roadmap-service` in namespace `devops`
- **THEN** the catalog shows the `gethomepage.dev/description` annotation text on the `roadmap-service` row

### Requirement: Multiple UI descriptions
The catalog command SHALL show one description line for each UI annotation of a service, sorted by namespace and name.

#### Scenario: Two UI annotations
- **WHEN** the fixture entry has two UI objects with different annotations
- **THEN** the row shows both texts on separate lines in a stable order

### Requirement: Description sources
The catalog command SHALL take each service description from its UI annotation, else from its `description` in `catalog.toml` of the environment tree, else show `none`.

#### Scenario: Three description sources
- **WHEN** the fixture has one service with an annotation, one service with a catalog `description` and no UI, and one service with neither
- **THEN** the three rows show the annotation text, the catalog text and `none`

### Requirement: Duplicate description
The catalog command SHALL exit 1 when a catalog entry has a `description` and a UI object of the same service carries the annotation.

#### Scenario: Description in two places
- **WHEN** the fixture `roadmap-service` entry has `description` and its Ingress carries `gethomepage.dev/description`
- **THEN** the command exits 1 and names `roadmap-service`

### Requirement: Unclaimed workload
The catalog command SHALL exit 1 when a rendered workload belongs to no catalog entry.

#### Scenario: No entry
- **WHEN** the fixture render holds workload `open-webui` and no entry claims it
- **THEN** the command exits 1 and names `open-webui`

### Requirement: Missing object
The catalog command SHALL exit 1 when an entry names an Application or a workload that the render does not hold.

#### Scenario: Missing workload
- **WHEN** a fixture entry names workload `gone` and no render holds it
- **THEN** the command exits 1 and names `gone`

### Requirement: Unknown SLO or dashboard name
The catalog command SHALL exit 1 when a Sloth spec or a dashboard table names an unknown service or workload.

#### Scenario: Unknown Sloth service
- **WHEN** a fixture Sloth spec under `devops/monitoring/slos/` has `service = "unknown"` and the catalog holds no `unknown`
- **THEN** the command exits 1 and names `unknown`

### Requirement: Missing SLO or dashboard is not an error
The catalog command SHALL show `none` for a tier 1 or a tier 2 service with no SLO or no dashboard.

#### Scenario: Tier 1 with no SLO
- **WHEN** a fixture tier 1 service has no Sloth spec and no service dashboard table
- **THEN** the command exits 0 and the row shows `none` for the SLO and the dashboard

### Requirement: Check drift
The catalog command SHALL exit 1 when `--check` finds a difference, and exit 0 when the file matches.

#### Scenario: Out-of-date file
- **WHEN** the test runs `devops k8s catalog --check --k8s-dir <fixture>` on an out-of-date file and then on the current file
- **THEN** the first run exits 1 and the second run exits 0

### Requirement: Dry run
The catalog command SHALL make zero requests and run no `helm` with `--dry-run`, and SHALL print for each chart source the `helm template` command built by the shared command builder that `application_renders` uses (including `releaseName`, OCI `oci://<repoURL>/<chart>` without `--repo`, `--namespace`, `--skip-tests`, and `--values`).

#### Scenario: Dry run
- **WHEN** the test runs `devops k8s catalog --dry-run --k8s-dir <fixture>` with a fake client and a fake subprocess
- **THEN** no request and no subprocess call is recorded, and the command lists each chart with the exact `helm template` command that `application_renders` yields

### Requirement: Sloth SLO join
The catalog command SHALL join each Sloth spec under `devops/monitoring/slos/` by its `service` field to the catalog entry with the same `name`.

#### Scenario: SLO join
- **WHEN** the fixture holds a Sloth spec under `devops/monitoring/slos/` with `service = "roadmap-service"`
- **THEN** the `roadmap-service` row shows the SLI, the objective and the window of that spec

### Requirement: Service dashboard join
The catalog command SHALL join each service dashboard from `monitoring/dashboards/services.toml` by namespace and workload.

#### Scenario: Dashboard join
- **WHEN** the fixture holds a service dashboard table for namespace `devops` and workload `roadmap-service`
- **THEN** the `roadmap-service` row shows that dashboard

### Requirement: Generated header
The catalog command SHALL write the generated line under the title of the markdown file.

#### Scenario: Generated header
- **WHEN** the test runs the command on a fixture
- **THEN** the first line under the title is "Generated by `uv run devops k8s catalog`. Do not edit this file."

### Requirement: JSON format
The catalog command SHALL write JSON with `--format json`.

#### Scenario: JSON format
- **WHEN** the test runs `devops k8s catalog --format json --k8s-dir <fixture>`
- **THEN** the command exits 0 and writes a JSON object with the services, SLOs, workloads, stores and cluster classes

### Requirement: CLI reference regenerated
`docs/CLI_REFERENCE.md` and the command page SHALL list `devops k8s catalog`.

#### Scenario: Docs generation
- **WHEN** `uv run devops docs generate` runs and then `uv run pre-commit run docs-check --hook-stage manual --all-files` runs
- **THEN** the docs check passes and the command page lists `devops k8s catalog`

### Requirement: The catalog reads a plain equals of a render as a string
`devops k8s catalog` SHALL read a plain scalar `=` of a render as the string `"="`, as Kubernetes reads it. PyYAML resolves such a scalar to the YAML 1.1 tag `tag:yaml.org,2002:value`. The shared safe loader SHALL construct that tag as a string on a subclass of the PyYAML loader, and `yaml.SafeLoader` and `yaml.CSafeLoader` SHALL stay unchanged.

#### Scenario: A chart render holds a CRD enum with a plain equals
- **WHEN** the render of a chart Application holds a CustomResourceDefinition whose enum lists `- '!='`, `- =`, `- =~` and `- '!~'`
- **THEN** `build_catalog` reads the render with no `ConstructorError` and lists the workloads of each Application

#### Scenario: The shared loader reads a plain equals
- **WHEN** `yaml.load_all` with `YAML_SAFE_LOADER` reads two documents, and the second holds the block sequence `- '!='`, `- =`, `- =~` and the flow sequence `[=, a]`
- **THEN** the second object holds the lists `["!=", "=", "=~"]` and `["=", "a"]`

### Requirement: Catalog reads product and tree SLO specs
`devops k8s catalog` SHALL read Sloth specs from both `<tree>/devops/monitoring/slos` and `<product_root>/monitoring/slos` (`resolve_product_root()`), overriding any matching `(service, name)` product spec with the environment tree spec.

#### Scenario: Product SLO listed when tree has no devops folder
- **WHEN** `devops k8s catalog --format json` runs from a repository holding `k8s/devops/monitoring/slos/roadmap-service-rounds.yaml` against a tree with `roadmap-service` and no `devops/monitoring/slos`
- **THEN** `slos` includes the `roadmap-service` SLO with source `product:monitoring/slos/roadmap-service-rounds.yaml`

#### Scenario: Environment tree overrides matching product SLO
- **WHEN** the environment tree defines an objective of `99.9` and the product base defines `99` for the same `(service, name)` pair
- **THEN** the catalog includes one SLO entry with objective `99.9%` and source starting with `tree:`

### Requirement: Catalog records SLO source and warns only when both roots are empty
Each listed SLO SHALL carry its root-labelled relative path in a `Source` column and `source` JSON field, and `devops k8s catalog` SHALL warn naming `devops/monitoring/slos` and `k8s/devops/monitoring/slos` only when both roots hold no specs.

#### Scenario: Both SLO roots hold no spec
- **WHEN** `devops k8s catalog --format json` runs with neither `<tree>/devops/monitoring/slos` nor `k8s/devops/monitoring/slos`
- **THEN** `slos` is empty and standard error names both `devops/monitoring/slos` and `k8s/devops/monitoring/slos`

### Requirement: Generated command page names both SLO roots
The `devops k8s catalog` help text and generated CLI documentation SHALL state both `devops/monitoring/slos` and `k8s/devops/monitoring/slos`.

#### Scenario: Docs generation after help text update
- **WHEN** `uv run devops docs generate` runs after updating `HELP.k8s.catalog`
- **THEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` exits 0

### Requirement: The catalog render pool follows the worker count
The catalog build MUST use `render_worker_count()` as the `max_workers` value of its thread pool.

#### Scenario: Catalog pool size
- **WHEN** The test patches `devops_cli.k8s.catalog.render_worker_count` to return 2, records the size of the thread pool of the module, and runs `build_catalog` with a fake environment that has one application.
- **THEN** The recorded size is 2.

### Requirement: A dashboard of an operator workload names its catalog service
The catalog command SHALL join a service table that sets `catalog_service` to the catalog entry of that name, when no rendered workload has the `namespace` and `workload` of the table. It SHALL exit 1 when the name is no entry of `catalog.toml`, when the entry has no workload in the namespace of the table, or when a render holds the workload.

#### Scenario: A workload that an operator makes
- **WHEN** `uv run pytest -n 4 tests/k8s/test_k8s_catalog.py -k operator_workload_joins` runs the catalog on a table with a workload that no render holds and `catalog_service = "worker"`
- **THEN** the command exits 0 and the `worker` row holds the dashboard

#### Scenario: A wrong catalog service
- **WHEN** `uv run pytest -n 4 tests/k8s/test_k8s_catalog.py -k wrong_catalog_service` runs the catalog on a table with no `catalog_service`, an unknown one, one with no workload in the namespace, or one for a rendered workload
- **THEN** each run exits 1

### Requirement: Repository from Application labels
The catalog SHALL take the repositories of a service from the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` of its Applications. It SHALL show each repository one time, in ascending order, in the column `Repository` of the markdown file and in the field `repositories` of the JSON output.

#### Scenario: Two labels give one repository
- **WHEN** the Application of a service has the owner label `dan-petty` and the repo label `homelab`
- **THEN** `repositories` of the service is `["dan-petty/homelab"]`, and its row shows `dan-petty/homelab`

#### Scenario: Two Applications name different repositories
- **WHEN** the labels of the two Applications of a service give `dan-petty/other` and `dan-petty/homelab`
- **THEN** `repositories` is `["dan-petty/homelab", "dan-petty/other"]`, and the row shows `dan-petty/homelab, dan-petty/other`

### Requirement: The check refuses an Application with no repository labels
`devops k8s catalog --check` SHALL exit 1 when an Application of a service lacks one of the two repository labels or has an empty value for it, with each `--format`. The error SHALL name the service and the Application.

#### Scenario: An Application has no repo label
- **WHEN** a test runs `devops k8s catalog --check` for a service whose Application has only the label `roadmap.devops-cli/owner`
- **THEN** the command exits 1, and the error names the service and the Application

### Requirement: A service with no Application has no repository
The catalog SHALL accept a service with an empty list `applications`, show no repository for it, and pass the check of the repository labels.

#### Scenario: A service has no Application
- **WHEN** an entry of `catalog.toml` has `applications = []`, and a test writes the catalog and runs `devops k8s catalog --check`
- **THEN** `repositories` is empty, the cell `Repository` of the row is empty, and the check exits 0
