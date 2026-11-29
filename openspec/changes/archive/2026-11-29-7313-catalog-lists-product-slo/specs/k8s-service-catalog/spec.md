## REMOVED Requirements

### Requirement: A tree with no SLO folder is said
**Reason**: Superseded by two-root SLO resolution across `devops/monitoring/slos` and `k8s/devops/monitoring/slos`.

## ADDED Requirements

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
- **THEN** `uv run devops ci --check --only docs` exits 0
