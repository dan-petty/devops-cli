# tool-passthrough-registry Delta Specification

## ADDED Requirements

### Requirement: Pass-through registry holds gh status, gh label list, and gh secret list read entries
`devops_cli.core.passthrough.REGISTRY` SHALL register `'gh status'`, `'gh label list'`, and `'gh secret list'` with `runner` equal to `run_gh`, `mode` equal to `'read'`, non-empty `owned_options` and `refused_options`, positive `run_cost` and `timeout`, and `mcp_allowlist` whose entries all define caps and belong to `owned_options`.

#### Scenario: Registry contains valid read contracts for status, label list, and secret list
- **WHEN** `tests/core/test_passthrough.py` inspects `REGISTRY['gh status']`, `REGISTRY['gh label list']`, and `REGISTRY['gh secret list']`
- **THEN** every entry has `mode == 'read'`, `runner is run_gh`, valid `mcp_allowlist` keys inside `owned_options`, and resolves cleanly via `resolve_devops_argv`
