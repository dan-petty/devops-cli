## MODIFIED Requirements

### Requirement: Schedule comment and ADR updated
The CI workflow MUST hold no schedule trigger and no schedule comment. ADR 0014 MUST no longer name the removed Dependency Freshness job, and ADR 0014 MUST name the homelab Renovate instance as the source of the freshness metric.

#### Scenario: Schedule comment and ADR after removal
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files`, `uv run pre-commit run zizmor --hook-stage manual --all-files`, and `uv run pre-commit run docs-check --hook-stage manual --all-files` run.
- **THEN** The command passes, `ci.yml` holds no schedule comment, and ADR 0014 holds no `Dependency Freshness` sentence and names the homelab Renovate instance.
