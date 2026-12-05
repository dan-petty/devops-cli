## MODIFIED Requirements

### Requirement: Documentation states refusal
The documentation SHALL name the protected route classes and the refusal behavior, including `deployment review` (`pending_deployments` and `deployment_protection_rule`).

#### Scenario: Documentation update
- **WHEN** `uv run devops docs check` validates `docs/commands/gh.md`, `docs/CLI_REFERENCE.md`, and `SECURITY.md`
- **THEN** the check exits 0 and each file names `deployment review`, `pending_deployments`, and `deployment_protection_rule` and states that agent writes on those routes are refused
