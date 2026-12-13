## ADDED Requirements

### Requirement: Converge plan list labels only real imports
The plan list that `devops tf converge` prints for the saved-plan review SHALL label an address `import` only when its change has `importing` set. It SHALL name the import with the create or update of the same change (`import, update`). It SHALL print no line for a `no-op` or `read` change with no import. The labels `create`, `update`, `destroy` and `replace` SHALL NOT change. Each other action SHALL get a line with its own name as the label, such as `forget`.

#### Scenario: No-op resources and a data source
- **WHEN** the saved plan of the private root holds 1 `no-op` change with `importing`, 2 `no-op` changes and 1 data source `read`
- **THEN** the plan list holds exactly 1 line, `import: <address of the import>`, and `PlanCounts.imports` is 1

#### Scenario: An import that also updates
- **WHEN** the saved plan of the private root holds 1 `update` change with `importing` and 1 `no-op` change
- **THEN** the plan list holds exactly 1 line, `import, update: <address of the import>`

#### Scenario: A forget action
- **WHEN** the saved plan holds 1 `forget` change of a `removed` block and 1 `no-op` change
- **THEN** the plan list holds exactly 1 line, `forget: <address of the change>`
