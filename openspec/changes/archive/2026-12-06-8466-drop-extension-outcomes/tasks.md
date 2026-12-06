# Tasks

## 1. Specification Update

- [x] 1.1 Update `Purpose` and `Requirement: Roadmap outcome panels` in `roadmap-outcome-monitoring` to drop extension outcomes and name only the six existing panels
  - Verification: `$ ! git grep -n -i -E "extended runs|extension outcomes" -- openspec/specs`
- [x] 1.2 Validate, archive, lint dashboards, and run pre-commit checks
  - Verification: `$ uv run devops openspec validate 8466-drop-extension-outcomes --strict && uv run devops grafana dashboards lint k8s/devops/dashboards && make lint`
