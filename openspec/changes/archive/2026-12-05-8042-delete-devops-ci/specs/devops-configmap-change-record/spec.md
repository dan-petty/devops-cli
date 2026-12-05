## MODIFIED Requirements

### Requirement: OpenSpec records the path and the choice
The OpenSpec change SHALL state how each value of the ConfigMap reaches the cluster today and SHALL name the chosen option with its sources.

#### Scenario: OpenSpec validator
- **WHEN** The validator `uv run pre-commit run openspec-validate --all-files` runs on the change.
- **THEN** It passes with a `## Feasibility` section that names the render, the apply path, the deferred audit log and the option's sources.

### Requirement: Docs describe the record
`k8s/README.md` SHALL describe the annotation keys, the history object, the `configmap_changed` record and the seven-day query, and the Go-live check of `docs/CLUSTER.md` SHALL keep its commands.

#### Scenario: Docs validator
- **WHEN** The validator `uv run pre-commit run docs-check --hook-stage manual --all-files` runs.
- **THEN** It passes with the new `k8s/README.md` section and the unchanged Go-live check commands of `docs/CLUSTER.md`.
