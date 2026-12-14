## ADDED Requirements

### Requirement: Self-repository workflow references are not remote pins
The inventory reader SHALL treat a workflow `uses:` reference starting with `$/` as a local self-repository reference alongside `./` and SHALL emit no component for it.

#### Scenario: A workflow calls a self-repository workflow with `$/`
- **WHEN** a workflow under `.github/workflows/` contains `uses: $/.github/workflows/publish.yml`
- **THEN** `read_inventory` emits no component for that reference
