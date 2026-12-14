# Design

## Decision

Define a module-level tuple `_LOCAL_PREFIXES = ("./", "$/")` in `src/devops_cli/research/workflow_pins.py` (and `_LOCAL_WORKFLOW_PREFIXES = ("./", "$/")` in `tests/invariants/test_workflow_contracts.py`) so both the inventory reader and the workflow contract test treat `./` and `$/` as local self-repository references.

## Rejected Alternatives

- Ignoring `$/` only in `test_inventory_repository.py`: would leave `devops research inventory` emitting broken versionless `Component` entries for every consumer repository that adopts `$/` syntax.
- Keeping `./.github/workflows/publish.yml` with `# zizmor: ignore[self-repository]` in `release.yml`: fights the Copier repository template on every update.
